// Contacts page (templates/contacts/main.html): the table beside the panel
// of the contact that is open.
//
// - Marks the open contact's row (.is-open), after a load and after any
//   swap (a row opening the panel, a search, a filter, a page).
// - Scrolls the open row into view on a full load (/contacts/<id>) and on
//   Back or Forward.
// - The arrow keys (with no dialog, menu or field in the way) open the row
//   before or after the open one; past a page's end they turn the page and
//   open that page's first (or last) row.
// - Keeps the search box's count to the table's.
// - On a phone, the panel's × closes it and puts /contacts/ in the address
//   bar (the link's href is the fallback); a contact the page opened by
//   itself (data-auto-opened) is not marked there, as it is not shown.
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
    panel().innerHTML = "";
    history.pushState({}, "", href || "/contacts/");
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

  document.addEventListener("DOMContentLoaded", function () {
    reveal(mark());
  });
  // The search box's count follows the table (a search, a page turned)
  function count() {
    var label = document.querySelector(".contacts-search-count");
    var body = document.getElementById("contacts-rows");
    if (!label || !body) return;
    var n = parseInt(body.getAttribute("data-count"), 10) || 0;
    label.textContent = n.toLocaleString("en-US");
  }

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
    reveal(mark());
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
