// Contacts page (templates/contacts/main.html): the table beside the panel
// of the contact that is open.
//
// - Marks the open contact's row (.is-open), after a load and after any
//   swap (a row opening the panel, a search, a filter).
// - Scrolls the open row into view on a full load (/contacts/<id>) and on
//   Back or Forward.
// - Close (the panel's ×, or Escape with no dialog open) empties the panel
//   and puts /contacts/ in the address bar; the link's href is the
//   fallback.
(function () {
  function panel() {
    return document.getElementById("contact-panel");
  }

  function openId() {
    var open = panel() && panel().querySelector("[data-contact-id]");
    return open ? open.getAttribute("data-contact-id") : null;
  }

  function mark() {
    if (!panel()) return null;
    document.querySelectorAll(".contacts-table tr.is-open").forEach(function (row) {
      row.classList.remove("is-open");
    });
    var id = openId();
    var row = id && document.getElementById("contact-" + id);
    if (row) row.classList.add("is-open");
    return row;
  }

  function close(href) {
    if (!panel() || !openId()) return;
    panel().innerHTML = "";
    history.pushState({}, "", href || "/contacts/");
    mark();
  }

  document.addEventListener("DOMContentLoaded", function () {
    var row = mark();
    if (row) row.scrollIntoView({ block: "center" });
  });

  document.addEventListener("htmx:afterSettle", mark);
  // Back and Forward load the page afresh into the body (hx-history="false")
  document.addEventListener("htmx:historyRestore", function () {
    var row = mark();
    if (row) row.scrollIntoView({ block: "center" });
  });

  document.addEventListener("click", function (e) {
    var link = e.target.closest("[data-panel-close]");
    if (!link) return;
    e.preventDefault();
    close(link.getAttribute("href"));
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !panel()) return;
    // Not while a dialog, a menu or a field has it
    if (document.querySelector("#htmx-modal-container .modal-dialog")) return;
    if (e.target.closest("input, textarea, select, .dropdown-menu")) return;
    close("/contacts/");
  });
})();
