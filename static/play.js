/* Bright Orbit: play a puzzle on screen.
   On a puzzle page the puzzle comes from the page's own #puzzle-data; on the home page, from #home-data
   (today's puzzle plus one of each other kind). Both are built by build.py from data/printables.json, the
   same data as the printable sheet; check.py verifies them. Plain JavaScript, no network requests
   except optional anonymous "played" / "solved" counts through GoatCounter when it is on the page.
   Kept in this browser only (privacy.html#on-your-device): your progress on each puzzle. */
(function () {
  "use strict";
  const SVG = "http://www.w3.org/2000/svg";

  /* ---------- small helpers ---------- */
  function make(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = text; }
    return n;
  }
  function attrs(n, o) { Object.keys(o).forEach((k) => n.setAttribute(k, o[k])); return n; }
  function button(label, cls, fn) {
    const b = make("button", cls || "pbtn", label);
    b.type = "button";
    if (fn) { b.addEventListener("click", fn); }
    return b;
  }
  function link(label, cls, href) {
    const a = make("a", cls, label);
    a.href = href;
    return a;
  }
  function sure() { return window.confirm("Start this puzzle again? What you have filled in will be cleared."); }

  /* Anonymous event counts (no personal data). Only when GoatCounter is loaded and the visitor
     has not asked not to be counted (the page sets no_onload for Do Not Track / Global Privacy Control). */
  const sent = {};

  /* ---------- one puzzle, mounted in `mount` ----------
     cfg: slug, data, pdf, hub; on the home page also name, href (the puzzle's own page), intro, home: true.
     `signal` removes window listeners when the home page swaps puzzles. */
  function run(mount, cfg, signal) {
    const data = cfg.data;
    const slug = cfg.slug;
    const PREFIX = "bo-play:" + slug + ":";
    function load(key) { try { const v = localStorage.getItem(PREFIX + key); return v ? JSON.parse(v) : null; } catch (e) { return null; } }
    function save(key, v) { try { localStorage.setItem(PREFIX + key, JSON.stringify(v)); } catch (e) { /* storage off */ } }
    function drop(key) { try { localStorage.removeItem(PREFIX + key); } catch (e) { /* storage off */ } }
    function count(what) {
      const path = what + "-" + slug;
      if (sent[path]) { return; }
      const gc = window.goatcounter;
      if (!gc || gc.no_onload || typeof gc.count !== "function") { return; }
      sent[path] = true;
      try {
        gc.count({ path: path, title: (what === "played" ? "Played on screen: " : "Solved on screen: ") + slug, event: true });
      } catch (e) { /* counting is never allowed to break the puzzle */ }
    }

    let shells = 0;
    function shell(kind, title, how) {
      shells += 1;
      const id = "play-h" + (shells > 1 ? shells : "");
      const box = attrs(make("section", "play-box player player-" + kind), { "aria-labelledby": id });
      const head = make("div", "p-head");
      const h = make("h2");
      h.id = id;
      if (cfg.home) { h.appendChild(link(cfg.name, "", cfg.href)); }
      else { h.textContent = title; }
      head.appendChild(h);
      if (how) { head.appendChild(make("p", "play-how", how)); }
      const board = make("div", "p-board");
      const side = make("div", "p-side");
      box.appendChild(head);
      box.appendChild(board);
      box.appendChild(side);
      mount.appendChild(box);
      return { board: board, side: side };
    }
    function statusLine(parent) {
      const s = attrs(make("p", "play-status"), { role: "status", "aria-live": "polite" });
      parent.appendChild(s);
      return (msg) => { s.textContent = msg; };
    }
    // the puzzle's own buttons first, then the quiet ones: the answer and printing
    function toolbar(parent, items) {
      const t = make("div", "play-tools");
      items.forEach((it) => t.appendChild(button(it[0], it[2] || "pbtn", it[1])));
      parent.appendChild(t);
      const more = make("div", "play-more");
      if (cfg.home) {
        more.appendChild(link("See the answer", "plink", cfg.href + "answers/"));
      }
      // on a puzzle page "Show the answer" sits directly under the puzzle, so it is not repeated here
      more.appendChild(link("Print this puzzle", "plink", cfg.pdf));
      parent.appendChild(more);
    }
    function doneBox(parent, title, text, board) {
      // the stamp is decoration: the message below and the status line say the same in words
      const stamp = attrs(make("div", "stamp", "Solved"), { "aria-hidden": "true" });
      stamp.hidden = true;
      board.appendChild(stamp);
      const d = make("div", "play-done");
      d.hidden = true;
      d.appendChild(make("h3", "", title));
      const p = make("p", "", text);
      d.appendChild(p);
      const links = make("p");
      links.appendChild(link("Try another puzzle", "btn", cfg.hub));
      d.appendChild(links);
      parent.appendChild(d);
      return { show: (msg) => { if (msg) { p.textContent = msg; } d.hidden = false; stamp.hidden = false; },
        hide: () => { d.hidden = true; stamp.hidden = true; } };
    }

    function meter(parent, total, unit) {
      const m = make("div", "meter");
      const t = make("span");
      const bar = attrs(make("progress"), { max: total, "aria-label": unit });
      m.appendChild(t);
      m.appendChild(bar);
      parent.appendChild(m);
      return (n) => { bar.value = n; t.textContent = n + " of " + total + " " + unit; };
    }

    /* ---------- Word search ---------- */
    function wordsearch(d) {
      const n = d.grid.length;
      const VEC = { E: [0, 1], W: [0, -1], S: [1, 0], N: [-1, 0], SE: [1, 1], NW: [-1, -1], NE: [-1, 1], SW: [1, -1] };
      const words = d.words.map((w) => {
        const key = w.word.replace(/[^A-Z]/g, "");
        const v = VEC[w.dir];
        const cells = [];
        for (let i = 0; i < key.length; i += 1) { cells.push((w.row - 1 + v[0] * i) * n + (w.col - 1 + v[1] * i)); }
        return { label: w.word, cells: cells, found: false };
      });
      const backwards = d.words.some((w) => ["W", "N", "NW", "SW"].indexOf(w.dir) >= 0);
      const ui = shell("wordsearch", "Find " + words.length + " words",
        "Tap a word's first letter, then its last. Words run across, down or on a slant" +
        (backwards ? ", some backwards." : "."));
      const grid = attrs(make("div", "ws-grid"), { role: "grid", "aria-label": "Word search, " + n + " rows by " + n + " columns" });
      grid.style.setProperty("--n", n);
      const cells = [];
      for (let r = 0; r < n; r += 1) {
        const row = attrs(make("div", "ws-row"), { role: "row" });
        for (let c = 0; c < n; c += 1) {
          const cell = attrs(make("div", "ws-cell", d.grid[r][c]), { role: "gridcell" });
          cell.tabIndex = r === 0 && c === 0 ? 0 : -1;
          cell.dataset.i = String(r * n + c);
          row.appendChild(cell);
          cells.push(cell);
        }
        grid.appendChild(row);
      }
      const wrap = make("div", "ws-wrap");
      wrap.appendChild(grid);
      const ink = document.createElementNS(SVG, "svg");
      attrs(ink, { class: "ws-ink", viewBox: "0 0 " + n + " " + n, "aria-hidden": "true", focusable: "false" });
      wrap.appendChild(ink);
      ui.board.appendChild(wrap);
      const say = statusLine(ui.side);
      const done = doneBox(ui.side, "You found every word!", "All " + words.length + " words are found. Well done.", ui.board);
      const progress = meter(ui.side, words.length, "words found");
      const list = attrs(make("ul", "ws-words"), { "aria-label": "Words to find" });
      words.forEach((w) => {
        const li = make("li");
        w.mark = attrs(make("span", "mark"), { "aria-hidden": "true" });
        li.appendChild(w.mark);
        li.appendChild(make("span", "word", w.label));
        w.li = li;
        list.appendChild(li);
      });
      ui.side.appendChild(list);
      toolbar(ui.side, [["Show me one word", hint], ["Start again", restart]]);
      ui.side.appendChild(make("p", "note", "You can also drag with a mouse, or use the arrow keys and Enter."));

      let start = null;
      let focusI = 0;
      let hintI = null;
      const rc = (i) => [Math.floor(i / n), i % n];
      const where = (i) => "row " + (rc(i)[0] + 1) + ", column " + (rc(i)[1] + 1);
      function relabel(i) {
        let s = cells[i].textContent + ", " + where(i);
        if (cells[i].classList.contains("found")) { s += ", in a found word"; }
        if (i === start) { s += ", chosen as the first letter"; }
        cells[i].setAttribute("aria-label", s);
      }
      // the highlighter: one rounded stroke from the first letter of each found word to its last
      function draw(fresh) {
        ink.textContent = "";
        words.forEach((w) => {
          if (!w.found) { return; }
          const a = rc(w.cells[0]), z = rc(w.cells[w.cells.length - 1]);
          const l = document.createElementNS(SVG, "line");
          attrs(l, { x1: a[1] + 0.5, y1: a[0] + 0.5, x2: z[1] + 0.5, y2: z[0] + 0.5, pathLength: 1 });
          if (w === fresh) { l.setAttribute("class", "fresh"); }
          ink.appendChild(l);
        });
      }
      function paint(fresh) {
        cells.forEach((c) => c.classList.remove("found"));
        words.forEach((w) => {
          if (w.found) { w.cells.forEach((i) => cells[i].classList.add("found")); }
          w.li.classList.toggle("found", w.found);
          w.mark.textContent = w.found ? "✓" : "";
          if (w.found) { attrs(w.mark, { role: "img", "aria-label": "found" }); w.mark.removeAttribute("aria-hidden"); }
          else { w.mark.removeAttribute("role"); w.mark.removeAttribute("aria-label"); w.mark.setAttribute("aria-hidden", "true"); }
        });
        cells.forEach((_, i) => relabel(i));
        progress(words.filter((w) => w.found).length);
        draw(fresh);
      }
      function setStart(i) {
        const old = start;
        start = i;
        if (old !== null) { cells[old].classList.remove("start"); relabel(old); }
        if (i !== null) { cells[i].classList.add("start"); relabel(i); }
      }
      function clearLine() { cells.forEach((c) => c.classList.remove("line")); }
      function lineCells(a, b) {
        const A = rc(a), B = rc(b), dr = B[0] - A[0], dc = B[1] - A[1];
        if (!(dr === 0 || dc === 0 || Math.abs(dr) === Math.abs(dc))) { return null; }
        const steps = Math.max(Math.abs(dr), Math.abs(dc)), sr = Math.sign(dr), sc = Math.sign(dc), out = [];
        for (let k = 0; k <= steps; k += 1) { out.push((A[0] + sr * k) * n + A[1] + sc * k); }
        return out;
      }
      const same = (x, y) => x.length === y.length && x.every((v, i) => v === y[i]);
      function persist() { save("found", words.filter((w) => w.found).map((w) => w.label)); }
      function tryLine(a, b) {
        count("played");
        setStart(null);
        clearLine();
        const line = lineCells(a, b);
        if (!line) { say("Those two letters are not in a straight line. Tap the first letter of a word again."); return; }
        const rev = line.slice().reverse();
        const match = (w) => same(w.cells, line) || same(w.cells, rev);
        const hit = words.find((w) => !w.found && match(w));
        if (!hit) {
          const already = words.find((w) => w.found && match(w));
          say(already ? already.label + " is already found." : "That is not one of the words. Try again: tap the first letter of a word.");
          return;
        }
        hit.found = true;
        if (hintI !== null) { cells[hintI].classList.remove("hint"); hintI = null; }
        paint(hit);
        persist();
        const got = words.filter((w) => w.found).length;
        if (got === words.length) {
          say("All " + words.length + " words found. Well done!");
          done.show();
          count("solved");
        } else {
          say("Found " + hit.label + "! " + got + " of " + words.length + " found.");
        }
      }
      function tap(i) {
        if (start === null) {
          setStart(i);
          count("played");
          say("First letter: " + cells[i].textContent + " (" + where(i) + "). Now tap the last letter of the word.");
        } else if (start === i) {
          setStart(null);
          say("Cleared. Tap the first letter of a word.");
        } else {
          tryLine(start, i);
        }
      }
      function setFocus(i, move) {
        cells[focusI].tabIndex = -1;
        focusI = i;
        cells[i].tabIndex = 0;
        if (move) { cells[i].focus(); }
      }
      function hint() {
        const w = words.find((x) => !x.found);
        if (!w) { return; }
        if (hintI !== null) { cells[hintI].classList.remove("hint"); }
        hintI = w.cells[0];
        cells[hintI].classList.add("hint");
        count("played");
        say("Look for " + w.label + ". It starts at the letter with the green ring, " + where(hintI) + ".");
      }
      function restart() {
        if (!sure()) { return; }
        words.forEach((w) => { w.found = false; });
        setStart(null);
        if (hintI !== null) { cells[hintI].classList.remove("hint"); hintI = null; }
        paint();
        drop("found");
        done.hide();
        say("Started again. Tap the first letter of a word.");
      }

      // pointer: a tap picks a letter; a mouse drag picks a whole line
      let down = null, dragging = false;
      function cellAt(x, y) {
        const el = document.elementFromPoint(x, y);
        const c = el && el.closest ? el.closest(".ws-cell") : null;
        return c && grid.contains(c) ? Number(c.dataset.i) : null;
      }
      grid.addEventListener("pointerdown", (e) => {
        if (e.pointerType === "mouse" && e.button !== 0) { return; }
        const i = cellAt(e.clientX, e.clientY);
        if (i === null) { return; }
        down = i;
        dragging = false;
        if (e.pointerType === "mouse") { e.preventDefault(); }
      });
      grid.addEventListener("pointermove", (e) => {
        if (down === null || e.pointerType !== "mouse") { return; }
        const i = cellAt(e.clientX, e.clientY);
        if (i === null) { return; }
        if (i !== down) { dragging = true; }
        if (dragging) {
          clearLine();
          const l = lineCells(down, i);
          if (l) { l.forEach((k) => cells[k].classList.add("line")); }
        }
      });
      window.addEventListener("pointerup", (e) => {
        if (down === null) { return; }
        const a = down;
        const i = cellAt(e.clientX, e.clientY);
        down = null;
        setFocus(i !== null ? i : a, false);
        if (dragging) {
          dragging = false;
          clearLine();
          if (i !== null && i !== a) { tryLine(a, i); }
          return;
        }
        if (i === a) { tap(a); }
      }, { signal: signal });
      grid.addEventListener("pointercancel", () => { down = null; dragging = false; clearLine(); });
      grid.addEventListener("keydown", (e) => {
        const p = rc(focusI);
        let r = p[0], c = p[1];
        switch (e.key) {
          case "ArrowRight": c = Math.min(n - 1, c + 1); break;
          case "ArrowLeft": c = Math.max(0, c - 1); break;
          case "ArrowDown": r = Math.min(n - 1, r + 1); break;
          case "ArrowUp": r = Math.max(0, r - 1); break;
          case "Home": c = 0; break;
          case "End": c = n - 1; break;
          case "Enter": case " ": e.preventDefault(); tap(focusI); return;
          case "Escape": if (start !== null) { setStart(null); say("Cleared. Tap the first letter of a word."); } return;
          default: return;
        }
        e.preventDefault();
        setFocus(r * n + c, true);
      });

      const saved = load("found") || [];
      words.forEach((w) => { w.found = saved.indexOf(w.label) >= 0; });
      paint();
      const got = words.filter((w) => w.found).length;
      if (got === words.length) { done.show(); say("All " + words.length + " words found. Well done!"); }
      else if (got) { say("Welcome back: " + got + " of " + words.length + " found."); }
    }

    /* ---------- Sudoku ---------- */
    function sudoku(d) {
      const many = d.puzzles.length > 1;
      d.puzzles.forEach((pz, k) => oneSudoku(pz, "s" + k, many));
    }
    function oneSudoku(pz, key, many) {
      const given = pz.grid, sol = pz.solution;
      const saved = load(key) || {};
      const vals = [], hinted = {};
      let wrong = {};
      for (let i = 0; i < 81; i += 1) {
        const s = saved.v && saved.v[i];
        vals.push(given[i] !== "." ? given[i] : (s && /[1-9]/.test(s) ? s : ""));
      }
      (saved.h || []).forEach((i) => { hinted[i] = true; });
      const ui = shell("sudoku", pz.level + " sudoku" + (many ? ", " + pz.label : ""),
        "Tap a square, then tap a number.");
      const grid = attrs(make("div", "su-grid"), { role: "grid", "aria-label": "Sudoku, 9 rows by 9 columns" });
      const cells = [];
      for (let r = 0; r < 9; r += 1) {
        const row = attrs(make("div", "su-row r" + r), { role: "row" });
        for (let c = 0; c < 9; c += 1) {
          const i = r * 9 + c;
          const cell = attrs(make("div", "su-cell c" + c + (given[i] !== "." ? " given" : "")), { role: "gridcell" });
          cell.tabIndex = -1;
          cell.style.setProperty("--d", r + c);
          cell.addEventListener("click", () => { select(i, true); });
          row.appendChild(cell);
          cells.push(cell);
        }
        grid.appendChild(row);
      }
      ui.board.appendChild(grid);
      const pad = attrs(make("div", "su-pad"), { role: "group", "aria-label": "Numbers to fill in" });
      const keys = [];
      for (let v = 1; v <= 9; v += 1) {
        const k = button(String(v), "", () => put(sel, String(v)));
        keys.push(k);
        pad.appendChild(k);
      }
      pad.appendChild(button("Erase", "erase", () => put(sel, "")));
      ui.side.appendChild(pad);
      const say = statusLine(ui.side);
      const done = doneBox(ui.side, "You solved it!", "Every row, column and box is complete. Well done.", ui.board);
      const progress = meter(ui.side, 81, "squares filled");
      toolbar(ui.side, [["Check my grid", check, "pbtn main"], ["Show one hint", hint], ["Start again", restart]]);
      ui.side.appendChild(make("p", "note", "Every row, column and 3 by 3 box needs 1 to 9 once each. " +
        "Arrow keys and number keys work too."));

      let sel = vals.indexOf("");
      if (sel < 0) { sel = 0; }
      const rc = (i) => [Math.floor(i / 9), i % 9];
      const box = (i) => Math.floor(rc(i)[0] / 3) * 3 + Math.floor(rc(i)[1] / 3);
      function render() {
        const sr = rc(sel);
        cells.forEach((cell, i) => {
          const p = rc(i);
          cell.textContent = vals[i];
          cell.classList.toggle("sel", i === sel);
          cell.classList.toggle("peer", i !== sel && (p[0] === sr[0] || p[1] === sr[1] || box(i) === box(sel)));
          cell.classList.toggle("same", i !== sel && vals[i] !== "" && vals[i] === vals[sel]);
          cell.classList.toggle("wrong", !!wrong[i]);
          cell.classList.toggle("hint", !!hinted[i]);
          cell.tabIndex = i === sel ? 0 : -1;
          cell.setAttribute("aria-selected", String(i === sel));
          let label = "Row " + (p[0] + 1) + ", column " + (p[1] + 1) + ": ";
          if (given[i] !== ".") { label += given[i] + ", printed in the puzzle"; }
          else if (vals[i]) { label += vals[i] + (hinted[i] ? ", from a hint" : "") + (wrong[i] ? ", marked wrong" : ""); }
          else { label += "empty"; }
          cell.setAttribute("aria-label", label);
        });
        progress(vals.filter((x) => x).length);
        // a number that already appears nine times is shown faded on the pad (it still works)
        keys.forEach((k, v) => {
          const all = vals.filter((x) => x === String(v + 1)).length >= 9;
          k.classList.toggle("full", all);
          if (all) { k.setAttribute("aria-label", (v + 1) + ", used nine times"); }
          else { k.removeAttribute("aria-label"); }
        });
      }
      function select(i, focus) {
        sel = i;
        render();
        if (focus) { cells[i].focus({ preventScroll: true }); }
      }
      function persist() {
        save(key, { v: vals.map((v, i) => (given[i] !== "." || !v ? "." : v)).join(""), h: Object.keys(hinted).map(Number) });
      }
      function solvedNow() {
        if (vals.join("") === sol) {
          say("Solved! Every row, column and box is complete.");
          grid.classList.add("solved");
          done.show();
          count("solved");
          return true;
        }
        return false;
      }
      function put(i, v) {
        if (given[i] !== ".") { say("That number is printed in the puzzle, so it stays. Pick an empty square."); return; }
        vals[i] = v;
        delete wrong[i];
        delete hinted[i];
        count("played");
        render();
        persist();
        if (!solvedNow()) {
          grid.classList.remove("solved");
          if (v) { say("Row " + (rc(i)[0] + 1) + ", column " + (rc(i)[1] + 1) + ": " + v + "."); }
          else { say("Erased."); }
        }
      }
      function check() {
        wrong = {};
        let nWrong = 0, empty = 0;
        vals.forEach((v, i) => {
          if (!v) { empty += 1; }
          else if (v !== sol[i]) { wrong[i] = true; nWrong += 1; }
        });
        render();
        count("played");
        if (nWrong) { say(nWrong + (nWrong === 1 ? " square needs" : " squares need") + " another look. " + (nWrong === 1 ? "It is" : "They are") + " marked in red with a wavy line."); }
        else if (empty) { say("Everything you have filled in is right. " + empty + (empty === 1 ? " square" : " squares") + " to go."); }
        else { solvedNow(); }
      }
      function hint() {
        let t = sel;
        if (given[t] !== "." || vals[t] === sol[t]) { t = vals.findIndex((v, i) => v !== sol[i]); }
        if (t < 0) { return; }
        vals[t] = sol[t];
        hinted[t] = true;
        delete wrong[t];
        sel = t;
        count("played");
        render();
        persist();
        if (!solvedNow()) { say("Hint: row " + (rc(t)[0] + 1) + ", column " + (rc(t)[1] + 1) + " is " + sol[t] + ". It is shown in green."); }
      }
      function restart() {
        if (!sure()) { return; }
        for (let i = 0; i < 81; i += 1) { vals[i] = given[i] !== "." ? given[i] : ""; }
        Object.keys(hinted).forEach((k) => delete hinted[k]);
        wrong = {};
        drop(key);
        grid.classList.remove("solved");
        done.hide();
        sel = vals.indexOf("");
        render();
        say("Started again.");
      }
      grid.addEventListener("keydown", (e) => {
        const p = rc(sel);
        let r = p[0], c = p[1];
        if (/^[1-9]$/.test(e.key)) { e.preventDefault(); put(sel, e.key); return; }
        switch (e.key) {
          case "ArrowRight": c = Math.min(8, c + 1); break;
          case "ArrowLeft": c = Math.max(0, c - 1); break;
          case "ArrowDown": r = Math.min(8, r + 1); break;
          case "ArrowUp": r = Math.max(0, r - 1); break;
          case "Home": c = 0; break;
          case "End": c = 8; break;
          case "Backspace": case "Delete": case "0": e.preventDefault(); put(sel, ""); return;
          default: return;
        }
        e.preventDefault();
        select(r * 9 + c, true);
      });
      render();
      if (vals.join("") === sol) { done.show(); say("Solved! Every row, column and box is complete."); }
      else if (saved.v) { say("Welcome back: your numbers are where you left them."); }
    }

    /* ---------- Cryptogram ---------- */
    function cryptogram(d) {
      const cipher = d.cipher, plain = d.plain;
      const key = {};
      for (let i = 0; i < cipher.length; i += 1) { if (/[A-Z]/.test(cipher[i])) { key[cipher[i]] = plain[i]; } }
      const locked = {};
      d.hints.forEach((h) => { locked[h.cipher] = true; });
      const shown = load("shown") || [];
      shown.forEach((c) => { if (key[c]) { locked[c] = true; } });
      const saved = load("map") || {};
      const guess = {};
      Object.keys(key).forEach((c) => {
        guess[c] = locked[c] ? key[c] : (/^[A-Z]$/.test(saved[c] || "") ? saved[c] : "");
      });
      const ui = shell("cryptogram", "Decode the saying",
        "Each code letter stands for one real letter. Type a letter in any box and every box with the same code letter fills in too. " +
        (d.hints.length > 1 ? "The hint letters are filled in for you." : "The hint letter is filled in for you."));
      const text = make("div", "cg-text");
      // boxes are sized for words of up to 7 letters; a longer word narrows them so it still fits a phone
      const longest = Math.max.apply(null, cipher.split(" ").map((w) => w.replace(/[^A-Z]/g, "").length));
      if (longest > 7) { text.style.setProperty("--n", longest); }
      const boxes = [];
      cipher.split(" ").forEach((word, wi) => {
        const w = make("div", "cg-word");
        let li = 0;
        for (const ch of word) {
          if (/[A-Z]/.test(ch)) {
            li += 1;
            const cell = make("label", "cg-cell");
            const inp = attrs(make("input"), {
              type: "text", autocomplete: "off", autocapitalize: "characters", autocorrect: "off", spellcheck: "false",
              inputmode: "text", enterkeyhint: "next",
            });
            inp.setAttribute("aria-label", "Word " + (wi + 1) + ", letter " + li + ", code letter " + ch);
            cell.appendChild(inp);
            cell.appendChild(attrs(make("span", "cg-code", ch), { "aria-hidden": "true" }));
            w.appendChild(cell);
            boxes.push({ el: inp, c: ch });
          } else {
            w.appendChild(attrs(make("span", "cg-punct", ch), { "aria-hidden": "true" }));
          }
        }
        text.appendChild(w);
      });
      ui.board.appendChild(text);
      const say = statusLine(ui.board);
      const done = doneBox(ui.side, "You decoded it!", plain, ui.board);
      const codes = Object.keys(key).length;
      const progress = meter(ui.side, codes, "code letters filled");
      const used = attrs(make("div", "cg-used"), { role: "img" });
      const tiles = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("").map((ch) => used.appendChild(make("b", "", ch)));
      ui.side.appendChild(attrs(make("p", "note", "Real letters you have used:"), { style: "margin: 14px 0 0" }));
      ui.side.appendChild(used);
      // the meter and the A to Z strip follow the guesses
      function tally() {
        const got = Object.keys(guess).map((k) => guess[k]).filter(Boolean);
        progress(got.length);
        tiles.forEach((t) => t.classList.toggle("on", got.indexOf(t.textContent) >= 0));
        used.setAttribute("aria-label", "Letters used so far: " + (got.length ? got.slice().sort().join(", ") : "none"));
      }
      toolbar(ui.side, [["Check my letters", check, "pbtn main"], ["Show one letter", reveal], ["Start again", restart]]);

      function paint() {
        boxes.forEach((b) => {
          b.el.value = guess[b.c];
          b.el.readOnly = !!locked[b.c];
          b.el.classList.toggle("locked", !!locked[b.c]);
          const base = b.el.getAttribute("aria-label").replace(/, (given|shown)$/, "");
          b.el.setAttribute("aria-label", base + (locked[b.c] ? ", given" : ""));
        });
        tally();
      }
      function persist() {
        const g = {};
        Object.keys(guess).forEach((c) => { if (!locked[c] && guess[c]) { g[c] = guess[c]; } });
        save("map", g);
        save("shown", shown);
      }
      function solvedNow() {
        if (Object.keys(key).every((c) => guess[c] === key[c])) {
          say("Solved! The saying is: " + plain);
          boxes.forEach((b, i) => b.el.style.setProperty("--d", i));
          text.classList.add("solved");
          done.show();
          count("solved");
          return true;
        }
        return false;
      }
      function setGuess(c, v) {
        guess[c] = v;
        boxes.forEach((b) => { if (b.c === c) { b.el.value = v; b.el.classList.remove("wrong"); } });
        tally();
        count("played");
        persist();
        if (solvedNow()) { return; }
        const other = v ? Object.keys(guess).find((k) => k !== c && guess[k] === v) : null;
        say(other ? "Note: you have also used " + v + " for code letter " + other + ". Each real letter is used for only one code letter." : "");
      }
      function focusBox(i) { if (i >= 0 && i < boxes.length) { boxes[i].el.focus(); } }
      function nextEmpty(i) {
        for (let k = 1; k <= boxes.length; k += 1) {
          const j = (i + k) % boxes.length;
          if (!boxes[j].el.value) { return j; }
        }
        return -1;
      }
      function highlight(c) { boxes.forEach((b) => b.el.classList.toggle("same", b.c === c)); }
      boxes.forEach((b, i) => {
        b.el.addEventListener("focus", () => { highlight(b.c); if (b.el.value) { b.el.select(); } });
        b.el.addEventListener("blur", () => highlight(null));
        b.el.addEventListener("input", () => {
          if (locked[b.c]) { b.el.value = guess[b.c]; return; }
          const m = b.el.value.toUpperCase().match(/[A-Z]/g);
          const v = m ? m[m.length - 1] : "";
          setGuess(b.c, v);
          if (v) { const j = nextEmpty(i); if (j >= 0) { focusBox(j); } }
        });
        b.el.addEventListener("keydown", (e) => {
          if (e.key === "Backspace" && !b.el.value) { e.preventDefault(); focusBox(i - 1); }
          else if (e.key === "ArrowLeft") { e.preventDefault(); focusBox(i - 1); }
          else if (e.key === "ArrowRight") { e.preventDefault(); focusBox(i + 1); }
          else if (e.key === "Delete" && !locked[b.c]) { e.preventDefault(); setGuess(b.c, ""); }
        });
      });
      function check() {
        boxes.forEach((b) => b.el.classList.remove("wrong"));
        const bad = Object.keys(guess).filter((c) => guess[c] && guess[c] !== key[c]);
        const empty = Object.keys(guess).filter((c) => !guess[c]).length;
        boxes.forEach((b) => { if (bad.indexOf(b.c) >= 0) { b.el.classList.add("wrong"); } });
        count("played");
        if (bad.length) { say(bad.length + (bad.length === 1 ? " code letter needs" : " code letters need") + " another look. Those boxes are marked in red."); }
        else if (empty) { say("Everything you have filled in is right. " + empty + (empty === 1 ? " code letter" : " code letters") + " to go."); }
        else { solvedNow(); }
      }
      function reveal() {
        const active = boxes.find((b) => b.el === document.activeElement);
        let c = active && guess[active.c] !== key[active.c] ? active.c : null;
        if (!c) { const b = boxes.find((x) => guess[x.c] !== key[x.c]); c = b ? b.c : null; }
        if (!c) { return; }
        guess[c] = key[c];
        locked[c] = true;
        shown.push(c);
        paint();
        persist();
        count("played");
        if (!solvedNow()) { say("Code letter " + c + " is " + key[c] + ". It is filled in everywhere."); }
      }
      function restart() {
        if (!sure()) { return; }
        shown.forEach((c) => { delete locked[c]; });
        shown.length = 0;
        Object.keys(guess).forEach((c) => { guess[c] = locked[c] ? key[c] : ""; });
        drop("map");
        drop("shown");
        boxes.forEach((b) => b.el.classList.remove("wrong"));
        paint();
        text.classList.remove("solved");
        done.hide();
        say("Started again.");
      }
      paint();
      if (Object.keys(key).every((c) => guess[c] === key[c])) { done.show(); say("Solved! The saying is: " + plain); }
    }

    /* ---------- Logic mystery ---------- */
    function logic(d) {
      const head = d.head, rows = d.rows, ncat = head.length;
      const values = head.map((_, ci) => rows.map((r) => r[ci]).slice().sort((a, b) => a.localeCompare(b)));
      const hot = rows[d.hot];
      const ui = shell("logic", "Solve it on screen",
        "Tap a square once for ✗ (not a match), twice for ✓ (a match), and a third time to clear it.");

      // 1. the clues: on a puzzle page they are already printed above; the home page writes them here
      if (cfg.home) {
        const story = make("div", "case");
        (cfg.intro || []).forEach((t) => story.appendChild(make("p", "", t)));
        story.appendChild(make("h3", "", "Clues"));
        const list = attrs(make("ol", "clues"), { id: "clues" });
        d.clues.forEach((t) => list.appendChild(make("li", "", t)));
        story.appendChild(list);
        ui.board.appendChild(story);
      }
      const ol = document.getElementById("clues");
      let ticks = load("ticks") || [];
      if (ol) {
        ol.classList.add("ticking");
        ol.parentNode.insertBefore(make("p", "note", "Tap a clue to tick it off once you have used it. Tap it again to untick it."), ol);
        Array.prototype.forEach.call(ol.children, (li, k) => {
          const b = button("", "clue");
          const m = attrs(make("span", "mark"), { "aria-hidden": "true" });
          b.appendChild(m);
          b.appendChild(make("span", "ctext", li.textContent));
          li.textContent = "";
          li.appendChild(b);
          const set = (on) => { b.setAttribute("aria-pressed", String(on)); m.textContent = on ? "✓" : ""; };
          set(ticks.indexOf(k) >= 0);
          b.addEventListener("click", () => {
            const on = b.getAttribute("aria-pressed") !== "true";
            set(on);
            ticks = on ? ticks.concat([k]) : ticks.filter((x) => x !== k);
            save("ticks", ticks);
            count("played");
          });
        });
      }

      // 2. the solving grid: tap once for a cross (not a match), twice for a tick (a match), a third time to clear
      const marks = load("grid") || {};
      const SYM = ["", "✗", "✓"];
      const WORD = ["blank", "crossed out", "ticked"];
      const plural = (h) => h.toLowerCase() + "s";
      const tables = make("div", "lg-tables");
      const gridButtons = [];
      for (let a = 0; a < ncat; a += 1) {
        for (let b = a + 1; b < ncat; b += 1) {
          const t = make("table", "lg-table");
          t.appendChild(make("caption", "", head[a] + "s and " + plural(head[b])));
          const thead = make("thead");
          const hr = make("tr");
          hr.appendChild(make("td"));
          values[b].forEach((v) => hr.appendChild(attrs(make("th", "", v), { scope: "col" })));
          thead.appendChild(hr);
          t.appendChild(thead);
          const tb = make("tbody");
          values[a].forEach((va, i) => {
            const tr = make("tr");
            tr.appendChild(attrs(make("th", "", va), { scope: "row" }));
            values[b].forEach((vb, j) => {
              const id = a + "." + b + "." + i + "." + j;
              const td = make("td");
              const btn = button("", "");
              const show = () => {
                const s = marks[id] || 0;
                btn.textContent = SYM[s];
                btn.className = s === 1 ? "no" : s === 2 ? "yes" : "";
                btn.setAttribute("aria-label", va + " and " + vb + ": " + WORD[s]);
              };
              btn.addEventListener("click", () => {
                marks[id] = ((marks[id] || 0) + 1) % 3;
                if (!marks[id]) { delete marks[id]; }
                show();
                save("grid", marks);
                count("played");
              });
              show();
              gridButtons.push(show);
              td.appendChild(btn);
              tr.appendChild(td);
            });
            tb.appendChild(tr);
          });
          t.appendChild(tb);
          const tw = make("div", "lg-wrap");
          tw.appendChild(t);
          tables.appendChild(tw);
        }
      }
      ui.board.appendChild(tables);

      // 3. the answer
      const fs = make("fieldset", "lg-answer");
      fs.appendChild(make("legend", "", "Your answer"));
      fs.appendChild(make("p", "", d.question));
      const picks = load("pick") || {};
      const asks = [0].concat(head.map((_, ci) => ci).filter((ci) => ci > 0 && ci !== d.given));
      const selects = {};
      asks.forEach((ci) => {
        const id = "lg-pick-" + ci;
        const lab = make("label", "", ci === 0 ? "Who?" : "Which " + head[ci].toLowerCase() + "?");
        lab.setAttribute("for", id);
        const s = make("select");
        s.id = id;
        s.appendChild(attrs(make("option", "", "Choose…"), { value: "" }));
        values[ci].forEach((v) => s.appendChild(attrs(make("option", "", v), { value: v })));
        s.value = picks[ci] || "";
        s.addEventListener("change", () => { picks[ci] = s.value; save("pick", picks); count("played"); });
        selects[ci] = s;
        fs.appendChild(lab);
        fs.appendChild(s);
      });
      ui.side.appendChild(fs);
      const say = statusLine(ui.side);
      const done = doneBox(ui.side, "You solved the case!", d.answer, ui.board);
      toolbar(ui.side, [["Check my answer", check, "pbtn main"], ["Start again", restart]]);

      function check() {
        count("played");
        if (asks.some((ci) => !selects[ci].value)) { say("Choose an answer in every box first."); return; }
        const right = asks.filter((ci) => selects[ci].value === hot[ci]).length;
        if (right === asks.length) {
          say("Right! " + d.answer);
          done.show();
          count("solved");
        } else if (selects[0].value === hot[0]) {
          say("You have the right person, but not everything else yet. Look at the clues again.");
        } else {
          say("Not quite yet. Look at the clues again, or look at the answer.");
        }
      }
      function restart() {
        if (!sure()) { return; }
        Object.keys(marks).forEach((k) => delete marks[k]);
        gridButtons.forEach((f) => f());
        ticks = [];
        if (ol) { ol.querySelectorAll(".clue").forEach((b) => { b.setAttribute("aria-pressed", "false"); b.querySelector(".mark").textContent = ""; }); }
        asks.forEach((ci) => { selects[ci].value = ""; });
        Object.keys(picks).forEach((k) => delete picks[k]);
        ["grid", "ticks", "pick"].forEach(drop);
        done.hide();
        say("Started again.");
      }
    }

    const players = { wordsearch: wordsearch, sudoku: sudoku, cryptogram: cryptogram, logic: logic };
    if (players[data.kind]) { players[data.kind](data); }
  }

  /* ---------- Home page: today's puzzle, with one click to the other kinds ---------- */
  function home(mount, list) {
    const d = new Date();
    const day = Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5);
    const today = list[day % list.length];
    const byKind = {};
    list.forEach((e) => { (byKind[e.kind] = byKind[e.kind] || []).push(e); });
    const pick = (kind) => (kind === today.kind ? today : byKind[kind][day % byKind[kind].length]);
    const tabs = Array.prototype.slice.call(document.querySelectorAll(".kind[data-kind]"));
    const line = document.querySelector("[data-today-date]");
    if (line) {
      line.textContent = d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
    }
    let current = null;
    function show(kind) {
      const e = pick(kind);
      if (current) { current.abort(); }
      current = new AbortController();
      mount.textContent = "";
      mount.setAttribute("data-kind", kind);
      mount.setAttribute("data-slug", e.slug);
      run(mount, Object.assign({ home: true, hub: mount.getAttribute("data-hub") }, e), current.signal);
      tabs.forEach((t) => {
        if (t.getAttribute("data-kind") === kind) { t.setAttribute("aria-current", "true"); }
        else { t.removeAttribute("aria-current"); }
      });
    }
    tabs.forEach((t) => {
      const kind = t.getAttribute("data-kind");
      if (!byKind[kind]) { return; }
      t.setAttribute("href", pick(kind).href);
      t.addEventListener("click", (ev) => {
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button) { return; }
        ev.preventDefault();
        show(kind);
      });
    });
    show(today.kind);
  }

  const mount = document.getElementById("play");
  if (!mount) { return; }
  function read(id) {
    const src = document.getElementById(id);
    if (!src) { return null; }
    try { return JSON.parse(src.textContent); } catch (e) { return null; }
  }
  const list = read("home-data");
  if (list && list.length) { home(mount, list); return; }
  const data = read("puzzle-data");
  if (data) {
    // the player carries its own print link; the plain print and answer links stay for browsers without JavaScript
    const plain = document.querySelector(".printable .actions");
    if (plain) { plain.hidden = true; }
    run(mount, { slug: mount.getAttribute("data-slug"), data: data, pdf: mount.getAttribute("data-pdf"), hub: mount.getAttribute("data-hub") },
      new AbortController().signal);
  }
})();
