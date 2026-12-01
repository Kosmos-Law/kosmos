/* The row is the target (docs/decisions/2026-11-30-the-row-is-the-target.md).
   In a table marked .row-targets, a click anywhere on a body row that does
   not land on a control acts as a click on the row's primary: the one
   element marked .row-primary, a real link or button that keyboards and
   screen readers reach on their own. A click on a control (a link, a
   button, a field, an open menu) is the control's; a click that ends a text
   selection or carries a modifier key (shift-click selects, cmd-click
   opens a tab) is left alone. A delegated listener, not a link stretched
   over the row, so the row's text can still be selected and copied. */
(function () {
  var CONTROLS = [
    'a', 'button', 'input', 'select', 'textarea', 'label', 'summary',
    '[role="button"]', '[contenteditable]', '.dropdown-menu', '[data-row-ignore]'
  ].join(', ');

  document.addEventListener('click', function (event) {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.shiftKey || event.metaKey || event.ctrlKey || event.altKey) return;

    var row = event.target.closest('table.row-targets > tbody > tr');
    if (!row || event.target.closest(CONTROLS)) return;

    var selection = window.getSelection();
    if (selection && !selection.isCollapsed && row.contains(selection.anchorNode)) return;

    var primary = row.querySelector('.row-primary');
    if (primary) primary.click();
  });

  /* The head cell is the sort's target, as the row is the item's: a click
     anywhere in a column head that has a sort button sorts by it, unless
     it lands on another control there (an importance filter's menu). The
     button stays the one keyboards and screen readers reach. */
  document.addEventListener('click', function (event) {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.shiftKey || event.metaKey || event.ctrlKey || event.altKey) return;

    var head = event.target.closest('th');
    if (!head || event.target.closest(CONTROLS)) return;

    var sort = head.querySelector('.btn-sort');
    if (sort) sort.click();
  });
})();
