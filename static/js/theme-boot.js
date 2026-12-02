// The theme, applied before first paint. Loaded in <head>, ahead of the
// stylesheets' first use, by every page that carries the themes (base.html,
// base-minimal.html, registration, errors, the viewer and the intake chat),
// so the rules live here once; theme.js builds the Appearance settings on
// window.KosmosTheme.
//
// Four themes:
// - genmaicha (the default): light, or dark (Gruvbox's tokens with
//   Genmaicha's look, data-theme="dark" data-look="genmaicha")
// - matcha: Genmaicha's look in Matcha's colours (data-theme="matcha"
//   data-look="genmaicha"), light only
// - cosmic: Genmaicha's look in Nord's colours, light (data-theme=
//   "nord-light") or dark ("cosmic"); either side can stand under a sky,
//   still or moving (the sky key): the dark side under the landing page's
//   night sky ("kosmic", data-sky="night"), the light side under a cool
//   dawn with a few stars left (still "nord-light", data-sky="dawn")
// - prism: after Jira today, light (data-theme="prism") or dark (the
//   dark theme with Jira's dark colours and Prism's look,
//   data-theme="dark" data-look="prism")
//
// Genmaicha, Cosmic and Prism follow the device's light or dark unless
// this device is held to one (the scheme). The setting is also put on <html>
// as data-theme-setting, which the Appearance page reads.
(function () {
  var THEME_KEY = 'theme';
  var SCHEME_KEY = 'scheme';
  var SKY_KEY = 'sky';
  // The night sky's aurora, on unless turned off (data-sky-aurora="off" on <html>; not data-aurora,
  // which marks the aurora's own display for kosmic-aurora.js)
  var AURORA_KEY = 'aurora';
  // Marks a device whose stored settings are in this file's terms
  var VERSION_KEY = 'theme-version';
  var VERSION = '5';
  var THEMES = ['genmaicha', 'matcha', 'cosmic', 'prism'];
  var TWO_SIDED = ['genmaicha', 'cosmic', 'prism'];
  var SKIES = ['off', 'still', 'on'];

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
    'nord-light': ['cosmic', 'light'],
    nord: ['cosmic'],
    kosmic: ['cosmic', 'dark'],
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
    var stored = read(THEME_KEY);
    // Kosmic became Cosmic's dark side under the sky, moving unless its
    // motion was turned off
    if (stored === 'kosmic') {
      write(SKY_KEY, read('sky-motion') === 'off' ? 'still' : 'on');
    }
    // Nord light under its dawn (the rolled-back themes' Dawn sky) is
    // Cosmic's light side under the sky
    if (stored === 'nord-light' && read('dawn') === 'on') {
      write(SKY_KEY, read('sky-motion') === 'off' ? 'still' : 'on');
    }
    write('dawn', null);
    // Before the themes were four, a stored "cosmic" was Nord's dark
    // theme. The name is now the two-sided setting, so the old value is
    // read once, on a device that has not been through this (VERSION).
    var version = read(VERSION_KEY);
    if (stored === 'cosmic' && version !== '4' && version !== VERSION) {
      write(SCHEME_KEY, 'dark');
      write(SKY_KEY, 'off');
    }
    // Prism was light only: a device on it stays light (it gained a dark
    // side, picked under Light or dark), once; unless it was held to a
    // side already (the rolled-back themes' Prism had two)
    if (stored === 'prism' && version !== VERSION && !held) {
      write(SCHEME_KEY, 'light');
    }
    write(VERSION_KEY, VERSION);
    write('sky-motion', null);
    var moved = MOVED[stored];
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

  function sky() {
    var value = read(SKY_KEY);
    return SKIES.indexOf(value) === -1 ? 'off' : value;
  }

  function aurora() {
    return read(AURORA_KEY) === 'off' ? 'off' : 'on';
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
    if (value === 'cosmic') {
      var under = sky() !== 'off';
      if (!dark()) {
        return { theme: 'nord-light', look: 'genmaicha', sky: under ? 'dawn' : null };
      }
      return under
        ? { theme: 'kosmic', look: 'genmaicha', sky: 'night' }
        : { theme: 'cosmic', look: 'genmaicha', sky: null };
    }
    return dark() ? { theme: 'dark', look: 'prism' } : { theme: 'prism', look: null };
  }

  function apply() {
    var value = setting();
    var resolved = resolve(value);
    var root = document.documentElement;
    root.setAttribute('data-theme', resolved.theme);
    root.setAttribute('data-theme-setting', value);
    if (resolved.look) root.setAttribute('data-look', resolved.look);
    else root.removeAttribute('data-look');
    // The sky the page stands under, if any: the rules that let a sky
    // through (clear bars, the raised open tab) key on it, whichever sky
    if (resolved.sky) root.setAttribute('data-sky', resolved.sky);
    else root.removeAttribute('data-sky');
    root.setAttribute('data-sky-motion', sky() === 'still' ? 'off' : 'on');
    root.setAttribute('data-sky-aurora', aurora());
    return resolved;
  }

  migrate();
  apply();

  window.KosmosTheme = {
    THEME_KEY: THEME_KEY,
    SCHEME_KEY: SCHEME_KEY,
    SKY_KEY: SKY_KEY,
    AURORA_KEY: AURORA_KEY,
    media: media,
    read: read,
    write: write,
    setting: setting,
    scheme: scheme,
    sky: sky,
    aurora: aurora,
    twoSided: function (value) {
      return TWO_SIDED.indexOf(value) !== -1;
    },
    apply: apply,
  };
})();
