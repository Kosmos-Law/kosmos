// Contacts page (templates/contacts/main.html): the rail, the names and
// the panel of the contact that is open.
//
// - Marks the open contact's row (.is-open), after a load and after any
//   swap (a row opening the panel, a search, a filter, a page).
// - Leaves the page at its top on a full load (/contacts/<id>) and on Back
//   or Forward, so the panel is in sight; the arrow keys bring the row
//   they open into view.
// - The arrow keys (with no dialog, menu or field in the way) open the row
//   before or after the open one; past a page's end they turn the page and
//   open that page's first (or last) row.
// - Unmarks the rail's pick while a search (of everyone) is typed, and
//   clears the search from its ×.
// - On a phone, the panel is a drawer from the bottom: a swipe down on it,
//   a tap on the dimmed page round it, or Escape slides it closed and puts /contacts/
//   in the address bar (the link's href is the fallback); a contact the
//   page opened by itself (data-auto-opened) is not marked there, as it is
//   not shown.
(function () {
  var phone = window.matchMedia("(width <= 768px)");

  function panel() {
    return document.getElementById("contact-panel");
  }

  function card() {
    return panel() && panel().querySelector("[data-contact-id]");
  }

  function rows() {
    return Array.prototype.slice.call(
      document.querySelectorAll(".contacts-table tbody tr[id^='contact-']")
    );
  }

  function setOpen(row) {
    document.querySelectorAll(".contacts-table tr.is-open").forEach(function (other) {
      if (other !== row) other.classList.remove("is-open");
    });
    if (row) row.classList.add("is-open");
  }

  // The row the arrow keys last asked for, until its panel arrives: an
  // earlier panel settling must not pull the mark back to its own row
  var asked = null;

  function mark() {
    var open = card();
    if (open && open.hasAttribute("data-auto-opened") && phone.matches) open = null;
    var id = open && open.getAttribute("data-contact-id");
    if (asked && id !== asked) id = asked;
    else asked = null;
    var row = id && document.getElementById("contact-" + id);
    setOpen(row);
    return row;
  }

  // A step past the page's end turns the page (its pagination link), then
  // opens the new page's first row (a step on) or last (a step back)
  var turning = 0;

  function openRow(row) {
    asked = row.id.replace("contact-", "");
    setOpen(row);
    reveal(row, "nearest");
    var link = row.querySelector(".row-primary");
    if (link) link.click();
  }

  function step(by) {
    var list = rows();
    if (!list.length || turning) return;
    var at = list.indexOf(document.querySelector(".contacts-table tr.is-open"));
    if (at === -1) return openRow(list[by > 0 ? 0 : list.length - 1]);
    var next = list[at + by];
    if (next) return openRow(next);
    // Off the page: the pagination's < or > (links: <<, <, >, >>)
    var links = document.querySelectorAll(".contacts-results .pagination-row a");
    var turn = links[by > 0 ? 2 : 1];
    if (!turn || !turn.hasAttribute("hx-get")) return;
    turning = by;
    turn.click();
  }

  function close(href) {
    if (!card()) return;
    var box = panel();
    history.pushState({}, "", href || "/contacts/");
    // On a phone the drawer slides down first (none when motion is reduced)
    var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (phone.matches && !still) {
      box.classList.add("is-closing");
      setTimeout(function () {
        box.classList.remove("is-closing");
        box.style.transform = "";
        box.innerHTML = "";
        mark();
      }, 200);
      return;
    }
    box.style.transform = "";
    box.innerHTML = "";
    mark();
  }

  // The row brought into view when it is not, so a contact near the top
  // leaves the page (and its toolbar) where it is
  function reveal(row, block) {
    if (!row) return;
    var box = row.getBoundingClientRect();
    if (box.top < 0 || box.bottom > window.innerHeight) {
      row.scrollIntoView({ block: block || "center" });
    }
  }

  // The page opens at its top, the panel in sight, even when the open
  // row is far down the list (arriving from a matter's contacts)
  document.addEventListener("DOMContentLoaded", function () {
    mark();
  });
  // The toolbar's count follows the table (a search, a page turned)
  function count() {
    var label = document.querySelector(".contacts-count");
    var body = document.getElementById("contacts-rows");
    if (!label || !body) return;
    var n = parseInt(body.getAttribute("data-count"), 10) || 0;
    label.textContent = "Count: " + n.toLocaleString("en-US");
  }

  // The search's ×: empties it, and the names, the rail's mark and the
  // focus go back as if it had been typed away
  document.addEventListener("click", function (e) {
    var clear = e.target.closest(".contacts-search-clear");
    if (!clear) return;
    var input = document.getElementById("contacts-search");
    if (!input) return;
    input.value = "";
    var rail = document.querySelector(".contacts-rail");
    if (rail) rail.classList.remove("is-searching");
    // The search's own event (hx-trigger): the names come back at once
    input.dispatchEvent(new Event("search", { bubbles: true }));
    input.focus();
  });

  // While a search is typed the names are of everyone, so the rail does
  // not mark the list it had picked
  document.addEventListener("input", function (e) {
    if (e.target.id !== "contacts-search") return;
    var rail = document.querySelector(".contacts-rail");
    if (rail) rail.classList.toggle("is-searching", !!e.target.value.trim());
  });

  document.addEventListener("htmx:afterSettle", function (e) {
    count();
    var target = e.detail && e.detail.target;
    if (turning && target && target.id === "contacts-results") {
      var list = rows();
      var by = turning;
      turning = 0;
      if (list.length) return openRow(list[by > 0 ? 0 : list.length - 1]);
    }
    mark();
  });
  // Back and Forward load the page afresh into the body (hx-history="false")
  document.addEventListener("htmx:historyRestore", function () {
    mark();
  });

  // The drawer open on a phone (not a contact the page chose, not shown)
  function drawerOpen() {
    var open = card();
    return phone.matches && open && !open.hasAttribute("data-auto-opened");
  }

  // A tap on the dimmed page round the drawer closes it, and goes no further
  // (not to the row under it). A dialog the drawer opened is left alone.
  document.addEventListener(
    "click",
    function (e) {
      if (!drawerOpen() || panel().contains(e.target)) return;
      if (e.target.closest("#htmx-modal-container, .dropdown-menu")) return;
      if (document.querySelector("#htmx-modal-container .modal-dialog")) return;
      e.preventDefault();
      e.stopPropagation();
      close();
    },
    true
  );

  // A swipe down on the drawer drags it with the finger (only from its
  // top: scrolled down, a swipe scrolls it). Let go far enough down, or
  // flicked, it closes; otherwise it settles back.
  var drag = null;

  document.addEventListener(
    "touchstart",
    function (e) {
      if (!drawerOpen() || e.touches.length !== 1) return;
      var box = panel();
      if (!box.contains(e.target) || box.scrollTop > 0) return;
      box.classList.remove("is-settling");
      drag = { y: e.touches[0].clientY, at: Date.now(), dy: 0 };
    },
    { passive: true }
  );

  document.addEventListener(
    "touchmove",
    function (e) {
      if (!drag) return;
      var dy = e.touches[0].clientY - drag.y;
      // Up, it is a scroll of the drawer, not a drag
      if (dy <= 0 && !drag.dy) {
        drag = null;
        return;
      }
      drag.dy = Math.max(0, dy);
      panel().style.transform = "translateY(" + drag.dy + "px)";
      e.preventDefault();
    },
    { passive: false }
  );

  function release() {
    if (!drag) return;
    var box = panel();
    var flick = drag.dy / Math.max(1, Date.now() - drag.at) > 0.5;
    var far = drag.dy > Math.min(90, box.offsetHeight / 3);
    var moved = drag.dy;
    drag = null;
    if (!moved) return;
    if (far || flick) return close();
    box.classList.add("is-settling");
    box.style.transform = "";
  }

  document.addEventListener("touchend", release);
  document.addEventListener("touchcancel", release);

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !drawerOpen()) return;
    if (document.querySelector("#htmx-modal-container .modal-dialog")) return;
    close();
  });

  document.addEventListener("click", function (e) {
    if (e.isTrusted) asked = null;
    var link = e.target.closest("[data-panel-close]");
    if (!link) return;
    e.preventDefault();
    close(link.getAttribute("href"));
  });

  // Up and Down: the row above or below opens. The row is marked at once and
  // the panel follows; a panel still loading is dropped for the next (the
  // row link's hx-sync), so holding a key does not queue them up.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (!panel() || phone.matches) return;
    if (document.querySelector("#htmx-modal-container .modal-dialog")) return;
    if (e.target.closest("input, textarea, select, [contenteditable], .dropdown-menu")) return;
    e.preventDefault();
    step(e.key === "ArrowDown" ? 1 : -1);
  });
})();
