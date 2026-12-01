// The theme, applied before first paint. Loaded in <head>, ahead of the
// stylesheets' first use, by every page that carries the themes (base.html,
// base-minimal.html, registration, errors, the viewer and the intake chat),
// so the rules live here once; theme.js builds the Appearance settings on
// window.KosmosTheme.
//
// Five themes:
// - genmaicha (the default): light, or dark (Gruvbox's tokens with
//   Genmaicha's look, data-theme="dark" data-look="genmaicha")
// - matcha: Genmaicha's look in Matcha's colours (data-theme="matcha"
//   data-look="genmaicha"), light only
// - nord: Nord Light (data-theme="nord-light") or Nord dark ("cosmic")
// - prism: after Jira today (data-theme="prism"), light only
// - kosmic: Nord dark under the night sky
//
// Genmaicha and Nord follow the device's light or dark unless this device
// is held to one (the scheme). The setting is also put on <html> as
// data-theme-setting, which the Appearance page reads.
(function () {
  var THEME_KEY = 'theme';
  var SCHEME_KEY = 'scheme';
  var THEMES = ['genmaicha', 'matcha', 'nord', 'prism', 'kosmic'];
  var TWO_SIDED = ['genmaicha', 'nord'];

  // Retired and renamed settings, to the theme (and side) nearest them
  var MOVED = {
    auto: ['genmaicha'],
    light: ['matcha'],
    basic: ['matcha'],
    oxford: ['matcha'],
    paper: ['matcha'],
    letterhead: ['matcha'],
    sky: ['matcha'],
    kosmos: ['matcha'],
    latte: ['matcha'],
    'everforest-light': ['matcha'],
    'matcha-mist': ['matcha'],
    'matcha-lavender': ['matcha'],
    dark: ['genmaicha', 'dark'],
    'kosmos-dark': ['genmaicha', 'dark'],
    mocha: ['genmaicha', 'dark'],
    everforest: ['genmaicha', 'dark'],
    cosmic: ['nord', 'dark'],
    'nord-light': ['nord', 'light'],
  };

  var media = window.matchMedia('(prefers-color-scheme: dark)');

  function read(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  }

  function write(key, value) {
    try {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
    } catch (e) {
      /* storage unavailable: the defaults stand */
    }
  }

  function migrate() {
    // Genmaicha's own light-or-dark became the one every two-sided theme
    // shares
    var held = read('genmaicha-scheme');
    if (held && !read(SCHEME_KEY)) write(SCHEME_KEY, held);
    write('genmaicha-scheme', null);
    // Matcha's gradient is gone
    write('gradient', null);
    write('mist-intensity', null);
    var moved = MOVED[read(THEME_KEY)];
    if (moved) {
      write(THEME_KEY, moved[0]);
      if (moved[1]) write(SCHEME_KEY, moved[1]);
    }
  }

  function setting() {
    var value = read(THEME_KEY);
    return THEMES.indexOf(value) === -1 ? 'genmaicha' : value;
  }

  function scheme() {
    var value = read(SCHEME_KEY);
    return value === 'light' || value === 'dark' ? value : 'adapt';
  }

  function dark() {
    var held = scheme();
    return held === 'dark' || (held === 'adapt' && media.matches);
  }

  // The <html> attributes a setting puts on the page
  function resolve(value) {
    if (value === 'genmaicha') {
      return { theme: dark() ? 'dark' : 'genmaicha', look: 'genmaicha' };
    }
    if (value === 'matcha') return { theme: 'matcha', look: 'genmaicha' };
    if (value === 'nord') return { theme: dark() ? 'cosmic' : 'nord-light', look: null };
    if (value === 'prism') return { theme: 'prism', look: null };
    return { theme: 'kosmic', look: null };
  }

  function apply() {
    var value = setting();
    var resolved = resolve(value);
    var root = document.documentElement;
    root.setAttribute('data-theme', resolved.theme);
    root.setAttribute('data-theme-setting', value);
    if (resolved.look) root.setAttribute('data-look', resolved.look);
    else root.removeAttribute('data-look');
    root.setAttribute('data-sky-motion', read('sky-motion') === 'off' ? 'off' : 'on');
    return resolved;
  }

  migrate();
  apply();

  window.KosmosTheme = {
    THEME_KEY: THEME_KEY,
    SCHEME_KEY: SCHEME_KEY,
    media: media,
    read: read,
    write: write,
    setting: setting,
    scheme: scheme,
    twoSided: function (value) {
      return TWO_SIDED.indexOf(value) !== -1;
    },
    apply: apply,
  };
})();
