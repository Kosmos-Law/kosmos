// The theme, put on <html> before first paint. Every page that wears the
// app's themes loads this in its <head>, synchronously, before its
// stylesheets apply: base.html, base-minimal.html, errors.html, the sign-in
// pages (registration/base.html), the intake chat pages and the PDF viewer.
// theme.js (loaded at the foot of the page) repairs the stored value and
// runs the Appearance settings.
(function () {
  var root = document.documentElement;
  var deviceDark = window.matchMedia('(prefers-color-scheme: dark)').matches;

  // A setting the rolled-back four-theme Appearance saved (it marked them
  // theme-version 5: genmaicha, matcha, cosmic or prism, with the side in
  // "scheme" and the sky in "sky") becomes this page's own, once. Matcha
  // was Matcha here ("light"); Cosmic is Nord's light or dark, or Kosmic
  // under the sky; Prism is Prism.
  try {
    if (localStorage.getItem('theme-version') === '5') {
      var was = localStorage.getItem('theme');
      var side = localStorage.getItem('scheme');
      var dark = side === 'dark' || (side !== 'light' && deviceDark);
      var sky = localStorage.getItem('sky');
      var now = {
        genmaicha: 'genmaicha',
        matcha: 'light',
        cosmic: dark ? (sky === 'on' || sky === 'still' ? 'kosmic' : 'cosmic') : 'nord-light',
        prism: 'prism'
      }[was] || 'auto';
      localStorage.setItem('theme', now);
      if ((was === 'genmaicha' || was === 'prism') && (side === 'light' || side === 'dark')) {
        localStorage.setItem('genmaicha-scheme', side);
      }
      if (sky === 'still') localStorage.setItem('sky-motion', 'off');
      // Cosmic's light side under its sky was the dawn: Nord (light) with it
      if (was === 'cosmic' && !dark && (sky === 'on' || sky === 'still')) {
        localStorage.setItem('dawn', 'on');
      }
      ['theme-version', 'scheme', 'sky'].forEach(function (k) { localStorage.removeItem(k); });
    }
  } catch (e) {}

  var setting = localStorage.getItem('theme') || 'auto';
  // Retired themes map before first paint so a stored kosmos-dark doesn't
  // flash light; theme.js repairs the stored value on load.
  var legacy = {
    sky: 'light', kosmos: 'light', latte: 'light',
    'everforest-light': 'light', 'kosmos-dark': 'dark', mocha: 'dark',
    oxford: 'basic', letterhead: 'paper',
    'matcha-mist': 'light', 'matcha-lavender': 'light'
  };
  // Matcha Lavender became Matcha with a gradient: its wash carries
  // over, cool from the low intensity, warm otherwise.
  var gradient = localStorage.getItem('gradient');
  if (!gradient && (setting === 'matcha-lavender' || setting === 'matcha-mist')) {
    gradient = localStorage.getItem('mist-intensity') === 'low' ? 'cool' : 'warm';
  }
  if (legacy[setting]) setting = legacy[setting];
  var resolved = setting === 'auto' ? (deviceDark ? 'dark' : 'light') : setting;
  // Genmaicha and Prism have two sides: the light is the theme's own, the
  // dark is Gruvbox's dark theme marked with the theme's look (colors.css;
  // genmaicha.css, prism.css). The device says which, unless this device
  // is held to one (genmaicha-scheme, which both share).
  if (resolved === 'genmaicha' || resolved === 'prism') {
    var scheme = localStorage.getItem('genmaicha-scheme');
    root.setAttribute('data-look', resolved);
    if (scheme === 'dark' || (scheme !== 'light' && deviceDark)) resolved = 'dark';
  }
  root.setAttribute('data-theme', resolved);
  // Nord (light) under a cool dawn, where this device asks for it
  // (cosmic-dawn.css); no sky otherwise
  if (resolved === 'nord-light' && localStorage.getItem('dawn') === 'on') {
    root.setAttribute('data-sky', 'dawn');
  }
  if ((resolved === 'light' || resolved === 'paper') && (gradient === 'cool' || gradient === 'warm')) {
    root.setAttribute('data-wash', gradient);
  }
  root.setAttribute(
    'data-sky-motion',
    localStorage.getItem('sky-motion') === 'off' ? 'off' : 'on'
  );
  // The night sky's aurora, on unless turned off (kosmic.css)
  root.setAttribute(
    'data-sky-aurora',
    localStorage.getItem('aurora') === 'off' ? 'off' : 'on'
  );
})();
