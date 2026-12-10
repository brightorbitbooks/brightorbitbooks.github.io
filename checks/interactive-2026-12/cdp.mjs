// Tiny Chrome DevTools Protocol client for Microsoft Edge (Chromium) in headless mode.
// Node 22+ only (global fetch and WebSocket). No packages, nothing downloaded.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const EDGE = [
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
].find((p) => fs.existsSync(p));

export async function launch(port = 9333) {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "bo-edge-"));
  const proc = spawn(EDGE, [
    "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--no-first-run",
    "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-background-networking",
    "--disable-component-update", "--disable-features=msEdgeSidebarV2,EdgeCollections", "about:blank",
  ], { stdio: "ignore" });
  let ver;
  for (let i = 0; i < 60 && !ver; i += 1) {
    try { ver = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); } catch { await sleep(250); }
  }
  if (!ver) { throw new Error("browser did not start"); }
  return { proc, port, browser: ver.Browser, profile };
}

export async function newPage(port) {
  const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  return new Page(ws, t.id, port);
}

export class Page {
  constructor(ws, id, port) {
    this.ws = ws; this.targetId = id; this.port = port; this.n = 0; this.cbs = new Map(); this.handlers = [];
    this.errors = []; this.requests = new Map();
    ws.onmessage = (m) => {
      const d = JSON.parse(m.data);
      if (d.id && this.cbs.has(d.id)) {
        const { res, rej } = this.cbs.get(d.id);
        this.cbs.delete(d.id);
        if (d.error) { rej(new Error(JSON.stringify(d.error))); } else { res(d.result); }
      } else if (d.method) {
        if (d.method === "Runtime.exceptionThrown") { this.errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text); }
        if (d.method === "Log.entryAdded" && d.params.entry.level === "error") { this.errors.push("log: " + d.params.entry.text + " " + (d.params.entry.url || "")); }
        if (d.method === "Network.requestWillBeSent") { this.requests.set(d.params.requestId, { url: d.params.request.url, bytes: 0, done: false }); }
        if (d.method === "Network.loadingFinished") { const r = this.requests.get(d.params.requestId); if (r) { r.bytes = d.params.encodedDataLength; r.done = true; } }
        if (d.method === "Network.loadingFailed") { const r = this.requests.get(d.params.requestId); if (r) { r.failed = d.params.errorText || d.params.blockedReason; } }
        this.handlers.forEach((h) => h(d));
      }
    };
  }
  send(method, params = {}) {
    const id = ++this.n;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((res, rej) => this.cbs.set(id, { res, rej }));
  }
  once(method, timeout = 20000) {
    return new Promise((res, rej) => {
      const h = (d) => { if (d.method === method) { this.handlers = this.handlers.filter((x) => x !== h); res(d.params); } };
      this.handlers.push(h);
      setTimeout(() => rej(new Error("timeout waiting for " + method)), timeout);
    });
  }
  async init() {
    await this.send("Page.enable");
    await this.send("Runtime.enable");
    await this.send("Log.enable");
    await this.send("Network.enable");
    // never contact the real visit counter from a test run
    await this.send("Network.setBlockedURLs", { urls: ["*gc.zgo.at*", "*goatcounter.com*"] });
  }
  async viewport(kind) {
    if (kind === "phone") {
      await this.send("Emulation.setDeviceMetricsOverride", { width: 375, height: 812, deviceScaleFactor: 1, mobile: true });
      await this.send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
    } else {
      await this.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
      await this.send("Emulation.setTouchEmulationEnabled", { enabled: false });
    }
    this.kind = kind;
  }
  async go(url, settle = 400) {
    this.requests.clear();
    const loaded = this.once("Page.loadEventFired");
    await this.send("Page.navigate", { url });
    await loaded;
    await sleep(settle);
  }
  async ev(expr) {
    const r = await this.send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) { throw new Error("eval failed: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text)); }
    return r.result.value;
  }
  // centre of an element, scrolled into view, in viewport coordinates
  async centre(sel, index = 0) {
    // "instant": the site scrolls smoothly, and a tap must land where the element ends up
    const p = await this.ev(`(async () => { const el = document.querySelectorAll(${JSON.stringify(sel)})[${index}];
      if (!el) return null; const r0 = el.getBoundingClientRect();
      if (r0.top < 0 || r0.bottom > innerHeight) el.scrollIntoView({block: "center", inline: "nearest", behavior: "instant"});
      await new Promise(requestAnimationFrame);
      const r = el.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()`);
    if (!p) { throw new Error("no element " + sel + " #" + index); }
    return p;
  }
  async tapAt(x, y) {
    if (this.kind === "phone") {
      await this.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
      await this.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    } else {
      await this.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
      await this.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", buttons: 1, clickCount: 1 });
      await this.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", buttons: 0, clickCount: 1 });
    }
    await sleep(40);
  }
  async tap(sel, index = 0) { const p = await this.centre(sel, index); await this.tapAt(p.x, p.y); }
  async drag(a, b, steps = 6) {
    await this.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: a.x, y: a.y });
    await this.send("Input.dispatchMouseEvent", { type: "mousePressed", x: a.x, y: a.y, button: "left", buttons: 1, clickCount: 1 });
    for (let i = 1; i <= steps; i += 1) {
      const x = a.x + (b.x - a.x) * i / steps, y = a.y + (b.y - a.y) * i / steps;
      await this.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "left", buttons: 1 });
    }
    await this.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: b.x, y: b.y, button: "left", buttons: 0, clickCount: 1 });
    await sleep(40);
  }
  async key(key) {
    const named = { ArrowRight: 39, ArrowLeft: 37, ArrowUp: 38, ArrowDown: 40, Enter: 13, Backspace: 8, Tab: 9, " ": 32, Escape: 27 };
    const vk = named[key] || key.toUpperCase().charCodeAt(0);
    const printable = key.length === 1;
    const code = /^[0-9]$/.test(key) ? "Digit" + key : /^[a-z]$/i.test(key) ? "Key" + key.toUpperCase() : key === " " ? "Space" : key;
    await this.send("Input.dispatchKeyEvent", { type: printable ? "keyDown" : "rawKeyDown", key, code, windowsVirtualKeyCode: vk, text: printable ? key : undefined, unmodifiedText: printable ? key : undefined });
    await this.send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: vk });
    await sleep(15);
  }
  async shot(file, opts = {}) {
    let clip;
    if (opts.full) {
      const m = await this.send("Page.getLayoutMetrics");
      const s = m.cssContentSize || m.contentSize;
      clip = { x: 0, y: 0, width: Math.ceil(s.width), height: Math.min(Math.ceil(s.height), 16000), scale: 1 };
    } else if (opts.sel) {
      const r = await this.ev(`(() => { const el = document.querySelector(${JSON.stringify(opts.sel)}); const r = el.getBoundingClientRect();
        return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, vw: document.documentElement.clientWidth}; })()`);
      const pad = opts.pad ?? 10;
      clip = { x: Math.max(0, r.x - pad), y: Math.max(0, r.y - pad), width: Math.min(r.w + 2 * pad, r.vw), height: r.h + 2 * pad, scale: 1 };
    }
    const res = await this.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: !!clip, ...(clip ? { clip } : {}) });
    fs.writeFileSync(file, Buffer.from(res.data, "base64"));
    return file;
  }
  close() { try { this.ws.close(); } catch { /* closed */ } }
}
