// Redesign run: the older harness, extended to the home page, at 375 and 1366 px.
// Plays one puzzle of each kind to the end in a real browser engine (Microsoft Edge, Chromium, headless),
// using real touch (phone, 375 px) and mouse / keyboard (desktop, 1280 px) input events, and saves screenshots.
// Also checks: JavaScript off, print layout, text size memory, hub filters, event counts, console errors,
// outside requests and page weight.
//
//   py -m http.server 8765 --directory site/docs          (and, for page weight before, the old build on 8766)
//   node site/checks/redesign-2026-12/browser_play.mjs http://127.0.0.1:8765 [http://127.0.0.1:8766]
// Screenshots go to $SHOTS (default: a temp folder); only the text log is kept in the repo.
//
// The real visit counter is blocked in this browser; a stub records what play.js would send.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import os from "node:os";
import { launch, newPage, sleep } from "../interactive-2026-12/cdp.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SHOTS = process.env.SHOTS || path.join(os.tmpdir(), "bo-redesign-shots");
fs.mkdirSync(SHOTS, { recursive: true });
const BASE = (process.argv[2] || "http://127.0.0.1:8765").replace(/\/$/, "") + "/";
const BEFORE = process.argv[3] ? process.argv[3].replace(/\/$/, "") + "/" : null;

const log = [];
let fails = 0;
const say = (s) => { log.push(s); console.log(s); };
function ok(cond, what) { if (cond) { say("  PASS " + what); } else { fails += 1; say("  FAIL " + what); } }

const b = await launch(9335);
const p = await newPage(9335);
await p.init();
const emulate = p.viewport.bind(p);
p.viewport = async (kind) => {
  await emulate(kind);
  if (kind === "desktop") { await p.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false }); }
};
say(`Browser: ${b.browser} (headless), site: ${BASE}`);
const shot = async (name, opts) => { await sleep(500); return p.shot(path.join(SHOTS, name + ".png"), opts); };  // let the solved message finish its short fade-in
const data = () => p.ev(`document.getElementById("puzzle-data") ? JSON.parse(document.getElementById("puzzle-data").textContent)
  : JSON.parse(document.getElementById("home-data").textContent).find((e) => e.slug === document.getElementById("play").dataset.slug).data`);
const statusText = () => p.ev(`[...document.querySelectorAll(".play-status")].map(s => s.textContent).join(" | ")`);
const doneShown = () => p.ev(`[...document.querySelectorAll(".play-done")].some(d => !d.hidden)`);
async function stubCounter() {
  await p.ev(`(() => { window.__gc = []; window.goatcounter = window.goatcounter || {};
    window.goatcounter.count = (o) => window.__gc.push(o); return true; })()`);
}
async function checkEvents(slug) {
  const ev = await p.ev("window.__gc");
  const paths = ev.map((e) => e.path).sort();
  ok(JSON.stringify(paths) === JSON.stringify(["played-" + slug, "solved-" + slug]), `events sent once each: ${paths.join(", ")}`);
  ok(ev.every((e) => Object.keys(e).sort().join() === "event,path,title" && e.event === true), "events carry only path, title and event=true (no personal data)");
}
let homeKind = null;            // set while the puzzles are played on the home page
async function open(url) {
  await p.go(url);
  if (homeKind) { await p.tap(`.kind[data-kind="${homeKind}"]`); }
  await stubCounter();
}
async function fresh(url) {
  await p.go(url);
  await p.ev("localStorage.clear(), true");
  await open(url);
}
const errorsAtStart = () => p.errors.length;

// ----------------------------------------------------------------- word search
async function playWordsearch(slug, device) {
  say(`\nWord search, ${device}: ${slug}`);
  await p.viewport(device);
  const url = homeKind ? BASE : BASE + `printables/${slug}/`;
  await fresh(url);
  await shot(`wordsearch-${device}-page-top`);
  await shot(`wordsearch-${device}-start`, { sel: ".play-box" });
  const d = await data();
  const n = d.grid.length;
  const V = { E: [0, 1], W: [0, -1], S: [1, 0], N: [-1, 0], SE: [1, 1], NW: [-1, -1], NE: [-1, 1], SW: [1, -1] };
  const cellsOf = (w) => { const k = w.word.replace(/[^A-Z]/g, ""), v = V[w.dir]; return [0, k.length - 1].map((i) => (w.row - 1 + v[0] * i) * n + (w.col - 1 + v[1] * i)); };
  let skip = -1;
  if (device === "desktop") {
    // keyboard only: Tab-focus the grid, arrow keys to the first letter, Enter, arrow keys to the last letter, Enter
    const w = d.words[0], [a, z] = cellsOf(w);
    await p.ev(`document.querySelector(".ws-cell[tabindex='0']").focus(), true`);
    const moveTo = async (from, to) => {
      const [r0, c0, r1, c1] = [Math.floor(from / n), from % n, Math.floor(to / n), to % n];
      for (let k = 0; k < Math.abs(r1 - r0); k += 1) { await p.key(r1 > r0 ? "ArrowDown" : "ArrowUp"); }
      for (let k = 0; k < Math.abs(c1 - c0); k += 1) { await p.key(c1 > c0 ? "ArrowRight" : "ArrowLeft"); }
    };
    await moveTo(0, a); await p.key("Enter");
    await moveTo(a, z); await p.key("Enter");
    const focusRing = await p.ev(`getComputedStyle(document.activeElement).outlineStyle + " " + getComputedStyle(document.activeElement).outlineWidth`);
    ok(/^Found /.test(await statusText()), `${w.word} found with the keyboard alone: "${await statusText()}"`);
    ok(/solid 3px/.test(focusRing), `the focused letter shows a visible focus ring (${focusRing})`);
    skip = 0;
  }
  // a line that is not a word
  await p.tap(".ws-cell", 0);
  await p.tap(".ws-cell", n - 1 === cellsOf(d.words[0])[1] ? n - 2 : n - 1);
  const st = await statusText();
  ok(/not one of the words|not in a straight line|already found/.test(st) || /Found/.test(st), `a wrong line is refused: "${st}"`);
  // hint
  await p.tap(".play-tools button", 0);
  ok(/Look for/.test(await statusText()), "Show me one word gives a hint");
  let i = 0;
  for (const w of d.words) {
    const [a, z] = cellsOf(w);
    i += 1;
    if (i - 1 === skip) { continue; }
    // the whole grid on screen first, so both letters are measured where they will be tapped
    await p.ev(`document.querySelector(".ws-grid").scrollIntoView({block: "center", behavior: "instant"}), true`);
    const A = await p.centre(".ws-cell", a), Z = await p.centre(".ws-cell", z);
    if (device === "desktop" && i % 2 === 1) {       // drag with the mouse
      await p.drag(A, Z);
    } else if (device === "desktop") {               // click first and last letter
      await p.tapAt(A.x, A.y); await p.tapAt(Z.x, Z.y);
    } else {                                         // tap first letter, then last (every third word tapped last-to-first)
      if (i % 3 === 0) { await p.tapAt(Z.x, Z.y); await p.tapAt(A.x, A.y); } else { await p.tapAt(A.x, A.y); await p.tapAt(Z.x, Z.y); }
    }
    if (i === Math.floor(d.words.length / 2)) {
      // half way: reload, progress must come back
      await open(url);
      const found = await p.ev(`document.querySelectorAll(".ws-words li.found").length`);
      ok(found === i, `progress kept after reload (${found} of ${i} words)`);
    }
  }
  const found = await p.ev(`document.querySelectorAll(".ws-words li.found").length`);
  ok(found === d.words.length, `all ${d.words.length} words ticked off in the list`);
  ok(await doneShown(), `"all found" message shown: "${await statusText()}"`);
  await shot(`wordsearch-${device}-solved`, { sel: ".play-box" });
  return slug;
}

// ----------------------------------------------------------------- sudoku
async function playSudoku(slug, device) {
  say(`\nSudoku, ${device}: ${slug}`);
  await p.viewport(device);
  const url = homeKind ? BASE : BASE + `printables/${slug}/`;
  await fresh(url);
  await shot(`sudoku-${device}-page-top`);
  await shot(`sudoku-${device}-start`, { sel: ".play-box" });
  const pz = (await data()).puzzles[0];
  const empties = [...pz.grid].map((c, i) => (c === "." ? i : -1)).filter((i) => i >= 0);
  const first = empties[0];
  const wrongDigit = pz.solution[first] === "9" ? "1" : String(Number(pz.solution[first]) + 1);
  if (device === "phone") {
    await p.tap(".su-cell", first);
    await p.tap(".su-pad button", Number(wrongDigit) - 1);
  } else {
    await p.tap(".su-cell", first);
    await p.key(wrongDigit);
  }
  await p.tap(".play-tools button", 0);       // Check my grid
  ok(/1 square needs another look/.test(await statusText()) && (await p.ev(`document.querySelectorAll(".su-cell.wrong").length`)) === 1,
    `Check my grid marks the one wrong number: "${await statusText()}"`);
  await p.tap(".play-tools button", 1);       // Show one hint (fixes the selected wrong square)
  ok(/^Hint: row/.test(await statusText()) && (await p.ev(`document.querySelectorAll(".su-cell")[${first}].textContent`)) === pz.solution[first],
    "Show one hint fills the chosen square with the right number");
  let cur = first;
  if (device === "desktop") { await p.tap(".su-cell", first); }   // back to the grid after the buttons
  for (const i of empties.slice(1)) {
    if (device === "phone") {
      await p.tap(".su-cell", i);
      await p.tap(".su-pad button", Number(pz.solution[i]) - 1);
    } else {                                   // keyboard: arrow keys from the current square, then type
      const [r0, c0] = [Math.floor(cur / 9), cur % 9], [r1, c1] = [Math.floor(i / 9), i % 9];
      for (let k = 0; k < r1 - r0; k += 1) { await p.key("ArrowDown"); }
      for (let k = 0; k < c0 - c1; k += 1) { await p.key("ArrowLeft"); }
      for (let k = 0; k < c1 - c0; k += 1) { await p.key("ArrowRight"); }
      await p.key(pz.solution[i]);
      cur = i;
    }
  }
  const grid = await p.ev(`[...document.querySelectorAll(".su-cell")].map(c => c.textContent).join("")`);
  ok(grid === pz.solution, "the grid on screen equals the solution");
  ok(await doneShown(), `solved message shown: "${await statusText()}"`);
  await shot(`sudoku-${device}-solved`, { sel: ".play-box" });
  return slug;
}

// ----------------------------------------------------------------- cryptogram
async function playCryptogram(slug, device) {
  say(`\nCryptogram, ${device}: ${slug}`);
  await p.viewport(device);
  const url = homeKind ? BASE : BASE + `printables/${slug}/`;
  await fresh(url);
  await shot(`cryptogram-${device}-page-top`);
  await shot(`cryptogram-${device}-start`, { sel: ".play-box" });
  const d = await data();
  const letters = [...d.cipher].map((c, i) => [c, d.plain[i]]).filter(([c]) => /[A-Z]/.test(c));
  // one wrong letter, then Check
  const wrong = letters[0][1] === "Z" ? "q" : "z";
  await p.tap(".cg-cell input", 0);
  await p.key(wrong);
  const same = await p.ev(`[...document.querySelectorAll(".cg-cell input")].filter((x, i) => ${JSON.stringify(letters.map((l) => l[0]))}[i] === ${JSON.stringify(letters[0][0])}).every(x => x.value === ${JSON.stringify(wrong.toUpperCase())})`);
  ok(same, `typing once fills every box with code letter ${letters[0][0]}`);
  await p.tap(".play-tools button", 0);
  ok(/1 code letter needs another look/.test(await statusText()), `Check my letters finds the wrong letter: "${await statusText()}"`);
  // now type the right letters, once per code letter
  const done = new Set(d.hints.map((h) => h.cipher));
  for (let i = 0; i < letters.length; i += 1) {
    const [c, real] = letters[i];
    if (done.has(c)) { continue; }
    done.add(c);
    await p.tap(".cg-cell input", i);
    await p.key(real.toLowerCase());
  }
  const shown = await p.ev(`[...document.querySelectorAll(".cg-cell input")].map(x => x.value).join("")`);
  ok(shown === letters.map((l) => l[1]).join(""), "the boxes spell the saying");
  ok(await doneShown(), `solved message shown: "${await statusText()}"`);
  await shot(`cryptogram-${device}-solved`, { sel: ".play-box" });
  return slug;
}

// ----------------------------------------------------------------- logic
async function choose(selId, text) {
  // focus the list and type the shortest start of the option that no other option shares (select type-ahead)
  const opts = await p.ev(`[...document.getElementById(${JSON.stringify(selId)}).options].map(o => o.value).filter(Boolean)`);
  let k = 1;
  while (opts.filter((o) => o.toLowerCase().startsWith(text.slice(0, k).toLowerCase())).length > 1) { k += 1; }
  await p.ev(`document.getElementById(${JSON.stringify(selId)}).focus(), true`);
  for (const ch of text.slice(0, k)) { await p.key(ch); }
  await sleep(1100);   // let the select's type-ahead reset
  return p.ev(`document.getElementById(${JSON.stringify(selId)}).value`);
}
async function playLogic(slug, device) {
  say(`\nLogic mystery, ${device}: ${slug}`);
  await p.viewport(device);
  const url = homeKind ? BASE : BASE + `printables/${slug}/`;
  await fresh(url);
  await shot(`logic-${device}-page-top`);
  await p.ev(`document.getElementById("clues").scrollIntoView({behavior: "instant"}), true`);
  await shot(`logic-${device}-clues-start`, { sel: "#clues" });
  await shot(`logic-${device}-start`, { sel: ".play-box" });
  const d = await data();
  const hot = d.rows[d.hot];
  const nClues = await p.ev(`document.querySelectorAll("#clues .clue").length`);
  for (let k = 0; k < nClues; k += 1) { await p.tap("#clues .clue", k); }
  const ticked = await p.ev(`document.querySelectorAll('#clues .clue[aria-pressed="true"]').length`);
  ok(ticked === d.clues.length, `all ${d.clues.length} clues ticked off (${ticked})`);
  // mark the answer row in the first grid: one tick and crosses
  await p.tap(".lg-table button", 0); await p.tap(".lg-table button", 0);
  await p.tap(".lg-table button", 1);
  ok((await p.ev(`[...document.querySelectorAll(".lg-table button")].slice(0, 2).map(b => b.textContent).join("")`)) === "✓✗", "grid squares cycle to a tick and a cross");
  const asks = [0].concat(d.head.map((_, i) => i).filter((i) => i > 0 && i !== d.given));
  // a wrong answer first
  const wrongGuest = d.rows.find((r) => r !== hot)[0];
  await choose("lg-pick-0", wrongGuest);
  for (const ci of asks.slice(1)) { await choose("lg-pick-" + ci, hot[ci]); }
  await p.tap(".play-tools button", 0);
  ok(/Not quite/.test(await statusText()) && !(await doneShown()), `a wrong answer is refused: "${await statusText()}"`);
  const got = await choose("lg-pick-0", hot[0]);
  ok(got === hot[0], `picked ${got} with the keyboard`);
  await p.tap(".play-tools button", 0);
  ok(await doneShown(), `right answer accepted: "${await statusText()}"`);
  await shot(`logic-${device}-solved`, { sel: ".play-box" });
  await shot(`logic-${device}-clues-ticked`, { sel: "#clues" });
  return slug;
}

const e0 = errorsAtStart();
for (const [fn, slug, dev] of [
  [playWordsearch, "lovebirds-bird-sayings-large-print-word-search", "phone"],
  [playWordsearch, "winter-birds-large-print-word-search", "desktop"],
  [playSudoku, "daily-large-print-sudoku-1", "phone"],
  [playSudoku, "daily-large-print-sudoku-4", "desktop"],
  [playCryptogram, "heart-cryptogram-large-print", "phone"],
  [playCryptogram, "heart-cryptogram-large-print", "desktop"],
  [playLogic, "cozy-logic-mystery-case-17", "phone"],
  [playLogic, "cozy-logic-mystery-case-2", "desktop"],
]) {
  await fn(slug, dev);
  await checkEvents(slug);
}

// ----------------------------------------------------------------- the home page: one click to each kind, played to the end
for (const dev of ["phone", "desktop"]) {
  for (const [fn, kind] of [[playWordsearch, "wordsearch"], [playSudoku, "sudoku"], [playCryptogram, "cryptogram"], [playLogic, "logic"]]) {
    await p.viewport(dev);
    await p.go(BASE);
    await p.tap(`.kind[data-kind="${kind}"]`);
    const slug = await p.ev(`document.getElementById("play").dataset.slug`);
    ok((await p.ev(`document.querySelector('.kind[aria-current="true"]').dataset.kind`)) === kind, `home: one click shows ${kind} (${slug})`);
    homeKind = kind;
    say("(on the home page)");
    await fn(slug, dev);
    await checkEvents(slug);
    homeKind = null;
  }
}

// ----------------------------------------------------------------- every page: sideways scroll at both widths, largest text
say("\nEvery page at Largest text");
const urls = await (await fetch(BASE + "sitemap.xml")).text();
const paths = [...urls.matchAll(/<loc>https:\/\/[^/]+\/([^<]*)<\/loc>/g)].map((m) => m[1]).concat(["claude-code.html"]);
for (const dev of ["phone", "desktop"]) {
  await p.viewport(dev);
  const wide = [];
  for (const rel of paths) {
    await p.go(BASE + rel, 150);
    for (const size of ["", "2"]) {
      const over = await p.ev(`(() => { ${size ? 'document.documentElement.setAttribute("data-size", "2")' : 'document.documentElement.removeAttribute("data-size")'};
        return document.documentElement.scrollWidth - document.documentElement.clientWidth; })()`);
      if (over > 0) { wide.push(`/${rel} ${size ? "largest" : "normal"} +${over}px`); }
    }
  }
  ok(!wide.length, `${dev}: ${paths.length} pages, none scrolls sideways at Normal or Largest text` + (wide.length ? ": " + wide.join("; ") : ""));
}

// ----------------------------------------------------------------- hub, home, filters, text size
say("\nHome and printables hub");
for (const dev of ["phone", "desktop"]) {
  await p.viewport(dev);
  await p.go(BASE);
  await shot(`home-${dev}`);
  await shot(`home-${dev}-full`, { full: true });
  const first = await p.ev(`(() => { const list = JSON.parse(document.getElementById("home-data").textContent), d = new Date();
    const want = list[Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5) % list.length];
    return { players: document.querySelectorAll("#play .player").length, got: document.getElementById("play").dataset.slug, want: want.slug,
             date: document.querySelector("[data-today-date]").textContent, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; })()`);
  ok(first.players >= 1 && first.got === first.want, `home (${dev}): today's puzzle (${first.got}) is on screen with no click, dated "${first.date}"`);
  ok(first.sw === first.cw, `home (${dev}): no sideways scrolling (${first.sw} of ${first.cw})`);
  await p.go(BASE + "printables/?utm_source=ig-boost");
  await shot(`hub-${dev}`);
  await shot(`hub-${dev}-full`, { full: true });
}
await p.viewport("phone");
await p.go(BASE + "printables/?utm_source=ig-boost");
const today = await p.ev(`[document.querySelector("[data-today-title]").textContent, document.querySelector("[data-today-link]").getAttribute("href")]`);
say(`  today's pick: ${today[0]} -> ${today[1]}`);
const chips = await p.ev(`[...document.querySelectorAll(".chip")].map(c => c.textContent)`);
say(`  filter buttons: ${chips.join(" | ")}`);
await p.tap(".chip", chips.indexOf("Sudoku"));
let visible = await p.ev(`[...document.querySelectorAll(".pgroup [data-card]")].filter(c => !c.hidden).map(c => c.dataset.kind)`);
ok(visible.length === 8 && visible.every((k) => k === "sudoku"), `Sudoku filter shows the 8 sudoku cards (${visible.length})`);
await p.tap(".chip", chips.indexOf("Expert"));
visible = await p.ev(`[...document.querySelectorAll(".pgroup [data-card]")].filter(c => !c.hidden).length`);
ok(visible === 1, `Sudoku + Expert shows 1 card (${visible})`);
await p.ev(`document.getElementById("filters").scrollIntoView({behavior: "instant"}), true`);
await shot("hub-phone-filtered-sudoku-expert", { sel: "#filters" });
await p.tap(".chip", chips.indexOf("All puzzles")); await p.tap(".chip", chips.indexOf("Any level"));
visible = await p.ev(`[...document.querySelectorAll(".pgroup [data-card]")].filter(c => !c.hidden).length`);
ok(visible === 17, `All puzzles + Any level shows all 17 cards (${visible})`);
await p.ev("scrollTo(0,0), true");
await p.tap(".textsize button", 2);
await p.go(BASE + "printables/daily-large-print-sudoku-1/");
ok((await p.ev(`document.documentElement.getAttribute("data-size")`)) === "2", "text size Largest is remembered on the next page");
ok((await p.ev(`getComputedStyle(document.documentElement).fontSize`)) === "25px", "Largest = 25 px root text");
await shot("textsize-largest-phone");
await p.tap(".textsize button", 0);
ok((await p.ev(`document.documentElement.getAttribute("data-size")`)) === null, "Normal size restored");
const bodyPx = await p.ev(`Math.min(...[...document.querySelectorAll("main p, main li")].filter(e => e.offsetParent && e.textContent.trim().length > 40 && !e.closest(".kicker,.badges,.crumbs")).map(e => parseFloat(getComputedStyle(e).fontSize)))`);
ok(bodyPx >= 18, `smallest body paragraph text on the puzzle page is ${bodyPx} px (>= 18)`);
const small = await p.ev(`(() => { const out = []; for (const e of document.querySelectorAll("a, button, input, select, summary, [role=gridcell]")) {
  if (!e.offsetParent || e.closest("p:not(.actions):not(.cardbtn), li:not(.clues li)") && e.tagName === "A") continue;
  const r = e.getBoundingClientRect(); if (r.height < 44 || r.width < 44) out.push(e.tagName + "." + e.className + " " + Math.round(r.width) + "x" + Math.round(r.height)); }
  const groups = {}; out.forEach(s => { const k = s.split(" ")[0]; groups[k] = (groups[k] || []).concat(s.match(/\\d+x\\d+$/)[0]); });
  return Object.entries(groups).map(([k, v]) => k + " x" + v.length + " (e.g. " + v[0] + ")"); })()`);
say("  controls under 44 x 44 px on the phone sudoku page (inline text links excluded): " + (small.length ? small.join("; ") : "none"));

// ----------------------------------------------------------------- JavaScript off
say("\nJavaScript off");
await p.send("Emulation.setScriptExecutionDisabled", { value: true });
for (const slug of ["daily-large-print-sudoku-1", "lovebirds-bird-sayings-large-print-word-search", "cozy-logic-mystery-case-17"]) {
  await p.go(BASE + `printables/${slug}/`);
  const doc = await p.send("DOM.getDocument", { depth: -1 });
  const q = async (sel) => (await p.send("DOM.querySelector", { nodeId: doc.root.nodeId, selector: sel })).nodeId;
  const html = async (sel) => { const id = await q(sel); return id ? (await p.send("DOM.getOuterHTML", { nodeId: id })).outerHTML : null; };
  const playHtml = await html("#play");
  ok(playHtml && !/play-box/.test(playHtml), `${slug}: no on-screen controls without JavaScript`);
  ok(!!(await q(".sheet img")) && /Print this puzzle/.test(await html(".actions")) && /Show the answer/.test(await html("#answer")),
    `${slug}: printable sheet, Print this puzzle link and Show the answer are all there`);
}
await p.viewport("phone");
await p.go(BASE + "printables/daily-large-print-sudoku-1/");
await shot("nojs-sudoku-phone-page-top");
await p.go(BASE + "printables/");
await shot("nojs-hub-phone");
await p.send("Emulation.setScriptExecutionDisabled", { value: false });

// ----------------------------------------------------------------- print
say("\nPrint (Chromium print engine, US Letter; phone viewport, page not scrolled, so the lazy sheet picture has not loaded yet)");
await p.viewport("phone");
for (const [slug, want] of [["daily-large-print-sudoku-1", 1], ["lovebirds-bird-sayings-large-print-word-search", 1], ["cozy-logic-mystery-case-17", 2], ["heart-cryptogram-large-print", 1]]) {
  await p.go(BASE + `printables/${slug}/`);
  await p.ev(`(() => { const d = document.getElementById("answer"); if (d) d.open = true; return true; })()`);   // even with the answer open
  const pdf = await p.send("Page.printToPDF", { paperWidth: 8.5, paperHeight: 11, preferCSSPageSize: true, printBackground: false });
  const buf = Buffer.from(pdf.data, "base64").toString("latin1");
  const pages = (buf.match(/\/Type\s*\/Page[^s]/g) || []).length;
  ok(pages === want, `${slug}: prints ${pages} page(s), only the puzzle sheet(s) (expected ${want})`);
  const images = (buf.match(/\/Subtype\s*\/Image/g) || []).length;
  ok(images >= want, `${slug}: the sheet picture is in the printout (${images} image(s), PDF ${Math.round(buf.length / 1024)} KB), with the page not scrolled`);
  if (slug === "daily-large-print-sudoku-1") {
    await p.send("Emulation.setEmulatedMedia", { media: "print" });
    await shot("print-preview-sudoku", { full: true });
    await p.send("Emulation.setEmulatedMedia", { media: "" });
  }
}

// ----------------------------------------------------------------- reduced motion, errors, outside requests
await p.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await p.go(BASE + "printables/daily-large-print-sudoku-1/");
ok((await p.ev(`getComputedStyle(document.documentElement).scrollBehavior`)) === "auto", "prefers-reduced-motion: smooth scrolling off");
await p.send("Emulation.setEmulatedMedia", { features: [] });
const errs = p.errors.slice(e0);
ok(errs.length === 0, `no script errors or failed loads on any page (${errs.length})` + (errs.length ? ": " + errs.slice(0, 5).join(" / ") : ""));

// ----------------------------------------------------------------- page weight
say("\nPage weight (phone, first load, uncompressed local server; GitHub Pages also gzips HTML, CSS and JS)");
await p.send("Network.setCacheDisabled", { cacheDisabled: true });   // a first visit: nothing cached
async function weigh(base, rel) {
  await p.viewport("phone");
  await p.go(base + rel, 1500);
  const first = [...p.requests.values()];
  const sum = (rs) => rs.filter((r) => r.url.startsWith(base)).reduce((s, r) => s + r.bytes, 0);
  const firstBytes = sum(first);
  const outside = [...new Set(first.filter((r) => !r.url.startsWith("http://127.0.0.1")).map((r) => new URL(r.url).host + (r.failed ? " (blocked in test)" : "")))];
  await p.ev(`(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { scrollTo(0, y); await new Promise(r => setTimeout(r, 120)); } return true; })()`);
  await sleep(1200);
  const all = sum([...p.requests.values()]);
  const files = [...p.requests.values()].filter((r) => r.url.startsWith(base)).length;
  return { firstBytes, all, files, outside };
}
const kb = (n) => (n / 1024).toFixed(1) + " KB";
for (const rel of ["printables/", "printables/daily-large-print-sudoku-1/", ""]) {
  const after = await weigh(BASE, rel);
  let line = `  /${rel}  after: first screen ${kb(after.firstBytes)}, whole page scrolled ${kb(after.all)} (${after.files} files)`;
  if (BEFORE) {
    const before = await weigh(BEFORE, rel);
    line += `  |  before: first screen ${kb(before.firstBytes)}, whole page scrolled ${kb(before.all)} (${before.files} files)`;
  }
  say(line);
  say(`     requests to other hosts: ${after.outside.length ? after.outside.join(", ") : "none"}`);
}

say(`\nRESULT: ${fails ? "FAIL (" + fails + ")" : "PASS"}  (${log.filter((l) => l.includes(" PASS ")).length} checks passed)`);
fs.writeFileSync(path.join(HERE, "browser-play-output.txt"), log.join("\n") + "\n");
p.close();
b.proc.kill();
process.exit(fails ? 1 : 0);
