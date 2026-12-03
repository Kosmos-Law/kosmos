/* The head cell is the sort's target: a click anywhere in a column head
   that has a sort button (.btn-sort) sorts by it, unless it lands on
   another control there (an importance filter's menu) or carries a
   modifier key. The button stays the one keyboards and screen readers
   reach. The sorted column's chip and its direction are tables.css's,
   from the table's data-sort-dir. */
(function () {
  var CONTROLS = [
    'a', 'button', 'input', 'select', 'textarea', 'label', 'summary',
    '[role="button"]', '[contenteditable]', '.dropdown-menu'
  ].join(', ');

  document.addEventListener('click', function (event) {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.shiftKey || event.metaKey || event.ctrlKey || event.altKey) return;

    var head = event.target.closest('th');
    if (!head || event.target.closest(CONTROLS)) return;

    var sort = head.querySelector('.btn-sort');
    if (sort) sort.click();
  });
})();
