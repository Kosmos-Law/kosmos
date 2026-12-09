// The Contacts list's tick boxes. A plain click ticks one name (the box's
// own hx-post). Shift+click ticks every name from the last box clicked to
// this one, in one request.
(function () {
  let lastId = null;

  document.addEventListener('click', function (event) {
    const box = event.target.closest('.contact-check');
    if (!box) return;
    const id = box.dataset.contactId;

    if (event.shiftKey && lastId && lastId !== id) {
      const boxes = Array.from(document.querySelectorAll('.contact-check'));
      const from = boxes.findIndex(b => b.dataset.contactId === lastId);
      const to = boxes.indexOf(box);
      if (from >= 0) {
        // The range request stands in for the box's own
        event.preventDefault();
        event.stopPropagation();
        const [start, end] = from < to ? [from, to] : [to, from];
        const ids = boxes.slice(start, end + 1).map(b => b.dataset.contactId);
        const list = document.getElementById('contacts-list');
        htmx.ajax('POST', list.dataset.rangeUrl, {
          source: box,
          target: '#contacts-list',
          swap: 'outerHTML',
          values: { ids: ids },
        });
      }
    }
    lastId = id;
  }, true);
})();
