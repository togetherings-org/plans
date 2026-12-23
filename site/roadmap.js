// The roadmap's buttons, choices, and search box. Without JavaScript they stay hidden, and every row still opens.
// The full page has its rows closed; narrowing it in any way opens what's left.
(function () {
  "use strict";
  function all(selector, inside) {
    return Array.prototype.slice.call((inside || document).querySelectorAll(selector));
  }
  function one(selector) { return document.querySelector(selector); }
  var find = one(".find");
  if (!find) return;
  var group = "";
  var groups = all(".groups button");
  var pick = one(".pick"), open = one(".pick .open"), choices = one(".choices"), boxes = all(".choices input");
  var search = one(".find input[type=search]");
  var found = one(".found"), openAll = one(".open-all"), everything = one(".everything");
  var now = one(".now"), nothing = document.getElementById("nothing");
  var rows = all(".row");

  // Lower case without accents.
  function plain(text) {
    text = text.toLowerCase();
    return text.normalize ? text.normalize("NFD").replace(/[\u0300-\u036f]/g, "") : text;
  }
  function ticked(of) {
    return boxes.filter(function (b) { return b.checked && b.getAttribute("data-of") === of; })
                .map(function (b) { return b.value; });
  }
  function any(list, wanted) {
    return !wanted.length || list.some(function (x) { return wanted.indexOf(x) >= 0; });
  }

  // Either of two stages, or of two kinds, will do; a stage and a kind must both match. Kinds are about what's still
  // open: finished items show only when Finished is ticked too.
  function update() {
    var stages = ticked("stage"), kinds = ticked("kind");
    var words = plain(search.value).split(/\s+/).filter(Boolean);
    var narrow = !!(group || stages.length || kinds.length || words.length);
    var many = {}, shown = 0;
    function count(key) { many[key] = (many[key] || 0) + 1; }
    rows.forEach(function (row) {
      var mine = !group || row.parentNode.parentNode.getAttribute("data-group") === group;
      var name = plain(row.querySelector(".name").textContent), left = 0;
      all(".stage", row).forEach(function (part) {
        var stage = part.getAttribute("data-stage"), here = 0;
        var stageFits = any([stage], stages), current = stages.length > 0 || stage !== "done";
        all("li", part).forEach(function (item) {
          var text = name + " " + plain(item.textContent);
          var is = item.getAttribute("data-kinds").split("|").filter(Boolean);
          var fits = mine && words.every(function (w) { return text.indexOf(w) >= 0; });
          var kindFits = any(is, kinds) && (!kinds.length || current);
          if (fits && any(is, kinds)) count("stage " + stage);
          if (fits && stageFits && current) is.forEach(function (k) { count("kind " + k); });
          item.hidden = !(fits && stageFits && kindFits);
          if (!item.hidden) here++;
        });
        part.hidden = !here;
        left += here;
        var number = row.querySelector('.n[data-stage="' + stage + '"]');
        number.hidden = !here;
        number.querySelector("b").textContent = here;
      });
      row.hidden = narrow && !left;
      row.open = narrow && left > 0;
      shown += left;
    });
    all(".group").forEach(function (g) { g.hidden = !g.querySelector(".row:not([hidden])"); });
    // Beside each choice: how many there'd be. One that would show nothing can't be ticked.
    boxes.forEach(function (b) {
      var n = many[b.getAttribute("data-of") + " " + b.value] || 0;
      b.parentNode.querySelector(".many").textContent = n;
      b.disabled = !n && !b.checked;
      b.parentNode.className = b.disabled ? "off" : "";
    });
    var chosen = boxes.filter(function (b) { return b.checked; })
                      .map(function (b) { return b.parentNode.querySelector(".what").textContent; });
    one(".chosen").textContent = !chosen.length ? "Everything" : chosen[0] + (chosen.length > 1 ? " + " + (chosen.length - 1) : "");
    groups.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-group") === group)); });
    if (now) now.hidden = narrow;
    nothing.hidden = shown > 0;
    everything.hidden = !narrow;
    found.querySelector("p").textContent = shown + (shown === 1 ? " item" : " items");
    label();
  }

  function showing() { return rows.filter(function (r) { return !r.hidden; }); }
  function label() {
    openAll.hidden = !showing().length;
    openAll.textContent = showing().every(function (r) { return r.open; }) ? "Close all" : "Open all";
  }
  function showEverything() {
    group = "";
    search.value = "";
    boxes.forEach(function (b) { b.checked = false; });
    update();
  }
  function shut(back) {
    if (choices.hidden) return;
    choices.hidden = true;
    open.setAttribute("aria-expanded", "false");
    if (back) open.focus();
  }

  groups.forEach(function (b) {
    b.addEventListener("click", function () {
      group = b.getAttribute("data-group");
      update();
    });
  });
  boxes.forEach(function (b) { b.addEventListener("change", update); });
  search.addEventListener("input", update);
  open.addEventListener("click", function () {
    if (!choices.hidden) return shut();
    choices.hidden = false;
    open.setAttribute("aria-expanded", "true");
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") shut(pick.contains(document.activeElement)); });
  document.addEventListener("click", function (e) { if (!pick.contains(e.target)) shut(); });
  pick.addEventListener("focusout", function (e) { if (e.relatedTarget && !pick.contains(e.relatedTarget)) shut(); });
  openAll.addEventListener("click", function () {
    var opening = openAll.textContent === "Open all";
    showing().forEach(function (r) { r.open = opening; });
    label();
  });
  everything.addEventListener("click", function () {
    showEverything();
    open.focus({ preventScroll: true });          // the button that was pressed has gone
  });
  rows.forEach(function (r) { r.addEventListener("toggle", label); });

  // A link to a project (/plans/#lit) opens its row.
  function linked() {
    var row = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
    if (!row || rows.indexOf(row) < 0) return;
    if (row.hidden) showEverything();
    row.open = true;
    row.scrollIntoView();
  }
  find.hidden = found.hidden = false;
  update();
  linked();
  window.addEventListener("hashchange", linked);
  // A browser may put back what was ticked or typed before the page was left.
  window.addEventListener("pageshow", function () {
    if (search.value || boxes.some(function (b) { return b.checked; })) update();
  });
})();
