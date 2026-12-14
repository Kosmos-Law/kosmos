// Demo mode only (base.html loads it when DEMO_MODE is on): lets the page
// that frames the demo set its theme. The framing page posts
//   { type: 'kosmos-demo:appearance', theme, scheme, sky, aurora }
// and this writes whichever of those it sent into the Appearance settings
// (theme-boot.js) and applies them, with no reload. Messages from any
// origin but the ones named in DEMO_FRAME_ANCESTORS are ignored.
(function () {
  if (window.parent === window || !window.KosmosTheme) return;
  var script = document.currentScript;
  var origins = (script.getAttribute('data-origins') || '').split(' ').filter(Boolean);
  var ALLOWED = {
    theme: ['genmaicha', 'cosmic', 'prism'],
    scheme: ['adapt', 'light', 'dark'],
    sky: ['off', 'still', 'on'],
    aurora: ['on', 'off'],
  };

  window.addEventListener('message', function (event) {
    if (origins.indexOf(event.origin) === -1) return;
    var data = event.data;
    if (!data || data.type !== 'kosmos-demo:appearance') return;
    Object.keys(ALLOWED).forEach(function (key) {
      if (ALLOWED[key].indexOf(data[key]) !== -1) {
        window.KosmosTheme.write(key, data[key]);
      }
    });
    window.KosmosTheme.apply();
  });
})();
