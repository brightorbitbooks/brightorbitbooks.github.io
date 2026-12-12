/* Bright Orbit site helpers: text size, printables filters, today's puzzle.
   Plain JavaScript, no network requests. Every page works without it.
   Kept in this browser only (privacy.html#on-your-device): the chosen text size. */
(function () {
  "use strict";
  var SIZE_KEY = "bo-text-size";

  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function put(k, v) { try { if (v === null) { localStorage.removeItem(k); } else { localStorage.setItem(k, v); } } catch (e) { /* storage off: still works for this page */ } }
  function make(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = text; }
    return n;
  }

  /* ---- Text size: three sizes, remembered ---- */
  function textSize() {
    var host = document.querySelector(".top .wrap");
    if (!host) { return; }
    var sizes = [["0", "Normal"], ["1", "Large"], ["2", "Largest"]];
    var box = make("div", "textsize");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "Text size");
    var label = make("span", "textsize-label", "Text size");
    label.setAttribute("aria-hidden", "true");
    box.appendChild(label);
    var cur = get(SIZE_KEY);
    if (cur !== "1" && cur !== "2") { cur = "0"; }
    var buttons = sizes.map(function (s) {
      var b = make("button", "", "A");
      b.type = "button";
      b.setAttribute("aria-label", s[1] + " text");
      b.setAttribute("title", s[1] + " text");
      b.setAttribute("aria-pressed", String(s[0] === cur));
      b.addEventListener("click", function () { setSize(s[0]); });
      box.appendChild(b);
      return b;
    });
    function setSize(v) {
      if (v === "0") { document.documentElement.removeAttribute("data-size"); put(SIZE_KEY, null); }
      else { document.documentElement.setAttribute("data-size", v); put(SIZE_KEY, v); }
      buttons.forEach(function (b, i) { b.setAttribute("aria-pressed", String(sizes[i][0] === v)); });
    }
    host.appendChild(box);
  }

  /* ---- Printables hub: filter by kind and difficulty ---- */
  function filters() {
    var box = document.getElementById("filters");
    if (!box) { return; }
    var cards = Array.prototype.slice.call(document.querySelectorAll(".pgroup [data-card]"));
    var groups = Array.prototype.slice.call(document.querySelectorAll(".pgroup"));
    if (!cards.length) { return; }
    var kinds = [], levels = [];
    cards.forEach(function (c) {
      var k = c.getAttribute("data-kind"), l = c.getAttribute("data-level");
      var label = c.getAttribute("data-label") || k;
      if (!kinds.some(function (x) { return x[0] === k; })) { kinds.push([k, label]); }
      if (l && levels.indexOf(l) < 0) { levels.push(l); }
    });
    var order = ["easy", "medium", "hard", "expert"];
    levels.sort(function (a, b) { return order.indexOf(a) - order.indexOf(b); });
    var state = { kind: "all", level: "all" };
    var count = make("p", "filters-count");
    count.setAttribute("role", "status");

    function group(legend, key, items) {
      var fs = make("fieldset");
      fs.appendChild(make("legend", "", legend));
      var btns = [];
      [["all", key === "kind" ? "All puzzles" : "Any level"]].concat(items).forEach(function (it) {
        var b = make("button", "chip", it[1]);
        b.type = "button";
        b.setAttribute("aria-pressed", String(it[0] === "all"));
        b.addEventListener("click", function () {
          state[key] = it[0];
          btns.forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
          apply();
        });
        btns.push(b);
        fs.appendChild(b);
      });
      box.appendChild(fs);
    }
    function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

    function apply() {
      var shown = 0;
      cards.forEach(function (c) {
        var ok = (state.kind === "all" || c.getAttribute("data-kind") === state.kind) &&
                 (state.level === "all" || c.getAttribute("data-level") === state.level);
        c.hidden = !ok;
        if (ok) { shown += 1; }
      });
      groups.forEach(function (g) { g.hidden = !g.querySelector("[data-card]:not([hidden])"); });
      count.textContent = shown === 1 ? "Showing 1 puzzle." :
        shown ? "Showing " + shown + " puzzles." : "No puzzles match both choices. Try Any level.";
    }
    group("Kind of puzzle", "kind", kinds);
    if (levels.length > 1) {
      group("Difficulty (sudoku and logic mysteries)", "level", levels.map(function (l) { return [l, cap(l)]; }));
    }
    box.appendChild(count);
  }

  /* ---- Today's puzzle: picked from today's date, in this browser ---- */
  function today() {
    var sec = document.getElementById("today");
    var src = document.getElementById("today-data");
    if (!sec || !src) { return; }
    var picks;
    try { picks = JSON.parse(src.textContent); } catch (e) { return; }
    if (!picks.length) { return; }
    var d = new Date();
    var day = Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5);
    var p = picks[day % picks.length];
    var when = d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
    var q = function (s) { return sec.querySelector(s); };
    q("[data-today-h]").textContent = "Today's puzzle";
    q("[data-today-kicker]").textContent = when + " · " + p.kind + (p.level ? " · " + p.level : "");
    q("[data-today-title]").textContent = p.title;
    q("[data-today-link]").setAttribute("href", p.href);
    var img = q("[data-today-img]");
    if (img) { img.setAttribute("src", p.thumb); img.setAttribute("alt", p.alt || p.title); img.parentNode.setAttribute("href", p.href); }
  }

  textSize();
  filters();
  today();
})();
