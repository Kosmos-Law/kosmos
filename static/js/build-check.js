// A tab loaded before a deploy loads the page in full on its next click.
//
// Navigation is hx-boosted, so a click swaps in the new page's body and
// keeps this <head>, with the stylesheets and scripts the tab first
// loaded. The page's build is in <meta name="kosmos-build">, and every
// response carries the server's (X-Kosmos-Build, utils/build.py). When
// a boosted page comes back from a newer build, it is not swapped in: the
// browser goes to it as an ordinary page load, which brings the new
// stylesheets and scripts with it.
(function () {
  var meta = document.querySelector('meta[name="kosmos-build"]');
  if (!meta) return;

  document.body.addEventListener('htmx:beforeSwap', function (evt) {
    var detail = evt.detail;
    var config = detail.requestConfig || {};
    var headers = config.headers || {};
    if (!detail.boosted && headers['HX-Boosted'] !== 'true') return;
    // A boosted form's post is left to swap: going there again would
    // send it twice, or lose it
    if ((config.verb || 'get').toLowerCase() !== 'get') return;
    var build = detail.xhr && detail.xhr.getResponseHeader('X-Kosmos-Build');
    if (!build || build === meta.content) return;
    detail.shouldSwap = false;
    window.location.assign(detail.xhr.responseURL || config.path);
  });
})();
