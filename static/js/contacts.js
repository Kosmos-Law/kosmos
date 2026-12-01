// Contacts page (templates/contacts/main.html): the table beside the panel
// of the contact that is open.
//
// - Marks the open contact's row (.is-open), after a load and after any
//   swap (a row opening the panel, a search, a filter).
// - Scrolls the open row into view on a full load (/contacts/<id>) and on
//   Back or Forward.
// - The toolbar's toggle collapses the panel and brings it back; a row
//   opening a contact brings it back too.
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

  function layout() {
    return document.querySelector(".contacts-layout");
  }

  // The toolbar's toggle: collapsed, the panel is hidden and the table
  // takes the width; the open contact stays open (and its row marked).
  function collapse(collapsed) {
    var el = layout();
    if (!el) return;
    el.classList.toggle("panel-collapsed", collapsed);
    var button = document.querySelector("[data-panel-toggle]");
    if (!button) return;
    var label = collapsed ? "Show the contact" : "Hide the contact";
    button.setAttribute("title", label);
    button.setAttribute("aria-label", label);
    button.setAttribute("aria-pressed", collapsed ? "true" : "false");
    var icon = button.querySelector("i");
    if (icon) icon.className = collapsed ? "icon-panel-right-open" : "icon-panel-right-close";
  }

  function close(href) {
    if (!panel() || !openId()) return;
    panel().innerHTML = "";
    history.pushState({}, "", href || "/contacts/");
    mark();
  }

  // The open row brought into view when it is not, so a contact near the
  // top leaves the page (and its toolbar) where it is
  function reveal(row) {
    if (!row) return;
    var box = row.getBoundingClientRect();
    if (box.top < 0 || box.bottom > window.innerHeight) {
      row.scrollIntoView({ block: "center" });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    reveal(mark());
  });

  document.addEventListener("htmx:afterSettle", function (e) {
    var target = e.detail && e.detail.target;
    // A contact opened from a row shows its panel, collapsed or not
    if (target && target.id === "contact-panel") collapse(false);
    // The toolbar re-rendered (a filter): its toggle keeps the state
    else collapse(Boolean(layout() && layout().classList.contains("panel-collapsed")));
    mark();
  });
  // Back and Forward load the page afresh into the body (hx-history="false")
  document.addEventListener("htmx:historyRestore", function () {
    reveal(mark());
  });

  document.addEventListener("click", function (e) {
    var toggle = e.target.closest("[data-panel-toggle]");
    if (toggle) {
      collapse(!layout().classList.contains("panel-collapsed"));
      return;
    }
    var link = e.target.closest("[data-panel-close]");
    if (!link) return;
    e.preventDefault();
    close(link.getAttribute("href"));
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !panel()) return;
    if (layout() && layout().classList.contains("panel-collapsed")) return;
    // Not while a dialog, a menu or a field has it
    if (document.querySelector("#htmx-modal-container .modal-dialog")) return;
    if (e.target.closest("input, textarea, select, .dropdown-menu")) return;
    close("/contacts/");
  });
})();
