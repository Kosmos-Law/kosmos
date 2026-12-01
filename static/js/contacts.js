// Contacts page (templates/contacts/main.html): the table beside the panel
// of the contact that is open.
//
// - Marks the open contact's row (.is-open), after a load and after any
//   swap (a row opening the panel, a search, a filter, a page).
// - Scrolls the open row into view on a full load (/contacts/<id>) and on
//   Back or Forward.
// - The arrow keys move up and down the table, each row's contact opening
//   in the panel (with no dialog, menu or field in the way).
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
  document.addEventListener("htmx:afterSettle", mark);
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

  // Up and Down: the row above or below opens. Its row is marked at once
  // and the panel follows; a panel still loading is dropped for the next
  // (the row link's hx-sync), so holding a key does not queue them up.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (!panel() || phone.matches) return;
    if (document.querySelector("#htmx-modal-container .modal-dialog")) return;
    if (e.target.closest("input, textarea, select, [contenteditable], .dropdown-menu")) return;
    var list = rows();
    if (!list.length) return;
    var at = list.indexOf(document.querySelector(".contacts-table tr.is-open"));
    var next = at === -1 ? list[0] : list[at + (e.key === "ArrowDown" ? 1 : -1)];
    if (!next) return;
    e.preventDefault();
    asked = next.id.replace("contact-", "");
    setOpen(next);
    reveal(next, "nearest");
    var link = next.querySelector(".row-primary");
    if (link) link.click();
  });
})();
