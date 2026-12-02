/**
 * KosmosChartPalette
 * ---------------------
 * Generates theme-aware series colours for Chart.js. Most themes are
 * monochrome + one accent, so their charts are too: colours built in OKLCH at
 * low, constant chroma, anchored on the theme's accent hue (violet / gruvbox
 * aqua / Nord frost / everforest green); a gentle hue arc plus a lightness
 * ramp keeps adjacent stacked segments distinguishable. Prism, after Jira,
 * uses many colours, so its charts are categorical instead: one hue per
 * series from its own ramps (a `categorical` list), repeated a step lighter
 * past the end. Chart.js v4 accepts oklch(...) strings directly as fill /
 * grid / tick colours.
 *
 * make(n, theme)  -> array of n oklch() strings
 * axes(theme)     -> { grid, tick } oklch() strings for scales / legend
 * neutral(theme)  -> muted grey for catch-all / residual ("Other" / WIP) series
 * border(theme)   -> table-border colour (--border-medium) for outlining slices/bars
 */
window.KosmosChartPalette = (function () {
  const THEME = {
    // otherL = lightness of the near-neutral "Other" bucket. In light it sits
    // well above the series ramp so it recedes toward the page; in dark/cosmic
    // it stays mid so it recedes toward the dark surface.
    light: {
      // Violet family anchored on the --violet ramp (hue ~293, the app's
      // selection accent). Soft chroma so it reads as muted violet, not loud.
      hue: 293, hueSpan: 42, chroma: 0.07, lMin: 0.6, lMax: 0.82, otherL: 0.88,
      grid: "oklch(0.90 0 0)", tick: "oklch(0.45 0 0)",
    },
    dark: {
      hue: 142, hueSpan: 80, chroma: 0.06, lMin: 0.52, lMax: 0.76, otherL: 0.52,
      grid: "oklch(0.41 0.011 52)", tick: "oklch(0.69 0.035 76)",
    },
    cosmic: {
      hue: 210, hueSpan: 90, chroma: 0.055, lMin: 0.55, lMax: 0.8, otherL: 0.55,
      grid: "oklch(0.37 0.02 250)", tick: "oklch(0.78 0.03 250)",
    },
    kosmic: {
      // Cosmic under the sky: the same frost arc and polar axes.
      hue: 210, hueSpan: 90, chroma: 0.055, lMin: 0.55, lMax: 0.8, otherL: 0.55,
      grid: "oklch(0.37 0.02 250)", tick: "oklch(0.78 0.03 250)",
    },
    prism: {
      // Jira's many colours, one per series, from the --prism-* ramps
      // (palette.css; the hex each came from): the most distinct first, red
      // last so a small chart does not read as an alarm. Neutral axes on the
      // hairline grey.
      hue: 259, otherL: 0.9,
      categorical: [
        [0.601, 0.177, 259], // blue-600     #357DE8
        [0.668, 0.216, 311], // purple-500   #BF63F3
        [0.716, 0.112, 224], // teal-500     #42B2D7
        [0.735, 0.155, 53],  // orange-500   #F38A3F
        [0.704, 0.148, 160], // green-500    #2ABB7F
        [0.666, 0.171, 345], // magenta-500  #DA62AC
        [0.785, 0.16, 89],   // yellow-400   #E2B203
        [0.666, 0.187, 27],  // red-500      #F15B50
      ],
      grid: "oklch(0.901 0.004 271)", tick: "oklch(0.439 0.01 271)",
    },
    "prism-dark": {
      // Prism's dark side: the same hues a step brighter (the 400s, as
      // Jira's dark charts), on the dark hairline and the subtle grey
      hue: 259, otherL: 0.45,
      categorical: [
        [0.695, 0.137, 259], // blue-400     #669DF1
        [0.714, 0.183, 312], // purple-400   #C97CF4
        [0.773, 0.093, 222], // teal-400     #6CC3E0
        [0.794, 0.135, 55],  // orange-400   #FEA362
        [0.765, 0.14, 162],  // green-400    #4BCE97
        [0.713, 0.164, 344], // magenta-400  #E774BB
        [0.785, 0.16, 89],   // yellow-400   #E2B203
        [0.709, 0.167, 26],  // red-400      #F87168
      ],
      grid: "oklch(0.367 0.007 264)", tick: "oklch(0.741 0.006 265)",
    },
    "nord-light": {
      // Cosmic's frost arc at light-theme lightness; cool polar axes.
      hue: 210, hueSpan: 90, chroma: 0.055, lMin: 0.6, lMax: 0.82, otherL: 0.88,
      grid: "oklch(0.90 0.008 250)", tick: "oklch(0.45 0.02 250)",
    },
    basic: {
      // Navy-to-azure arc around the reference UI's blues; cool slate axes.
      hue: 245, hueSpan: 50, chroma: 0.08, lMin: 0.55, lMax: 0.8, otherL: 0.9,
      grid: "oklch(0.92 0.005 240)", tick: "oklch(0.45 0.02 240)",
    },
    paper: {
      // Matcha's violet arc at Paper's lavender hue, a shade deeper to
      // hold on the darker ground; axes on the paper ladder.
      hue: 295, hueSpan: 42, chroma: 0.07, lMin: 0.57, lMax: 0.8, otherL: 0.86,
      grid: "oklch(0.88 0.021 88)", tick: "oklch(0.45 0.008 91)",
    },
    genmaicha: {
      // A green arc round Genmaicha's one accent; axes on the warm line.
      hue: 150, hueSpan: 50, chroma: 0.07, lMin: 0.5, lMax: 0.82, otherL: 0.88,
      grid: "oklch(0.86 0.026 85)", tick: "oklch(0.5 0.023 62.5)",
    },
    everforest: {
      // Green arc around the signature everforest green; mossy axes.
      hue: 135, hueSpan: 80, chroma: 0.055, lMin: 0.52, lMax: 0.76, otherL: 0.52,
      grid: "oklch(0.40 0.012 160)", tick: "oklch(0.78 0.035 95)",
    },
  };

  function params(theme) {
    return THEME[theme] || THEME.light;
  }

  function make(n, theme, opts) {
    const t = params(theme);
    const otherLast = opts && opts.otherLast;
    const colored = otherLast ? Math.max(n - 1, 1) : n;
    const out = [];
    for (let i = 0; i < n; i++) {
      // The trailing "Other" bucket reads as a light, near-neutral residual.
      if (otherLast && i === n - 1) {
        out.push(`oklch(${t.otherL.toFixed(3)} 0.012 ${t.hue.toFixed(1)})`);
        continue;
      }
      // A categorical theme: the list in order, a step lighter each time
      // round
      if (t.categorical) {
        const [l, c, h] = t.categorical[i % t.categorical.length];
        const round = Math.floor(i / t.categorical.length);
        const lighter = Math.min(l + round * 0.08, 0.9);
        out.push(`oklch(${lighter.toFixed(3)} ${c} ${h})`);
        continue;
      }
      const f = colored === 1 ? 0.5 : i / (colored - 1);
      const hue = t.hue - t.hueSpan / 2 + f * t.hueSpan;
      const l = t.lMin + f * (t.lMax - t.lMin);
      out.push(`oklch(${l.toFixed(3)} ${t.chroma} ${hue.toFixed(1)})`);
    }
    return out;
  }

  function axes(theme) {
    const t = params(theme);
    return { grid: t.grid, tick: t.tick };
  }

  // Catch-all / residual series ("Other"). Light is stone-250 — one step below
  // the table-header grey (stone-200), to offset the chart's lighter surround so
  // it reads the same. Dark/cosmic keep a mid-grey visible on the dark surface.
  const NEUTRAL = {
    light: "oklch(88.5% 0 none)",
    dark: "oklch(0.60 0.006 70)",
    cosmic: "oklch(0.62 0.006 250)",
    kosmic: "oklch(0.62 0.006 250)",
    "nord-light": "oklch(88.5% 0.008 250)",
    prism: "oklch(0.901 0.004 271)",
    "prism-dark": "oklch(0.439 0.01 271)",
    basic: "oklch(90% 0.005 240)",
    paper: "oklch(0.88 0.021 88)",
    genmaicha: "oklch(0.88 0.021 88)",
    everforest: "oklch(0.60 0.01 150)",
  };

  function neutral(theme) {
    return NEUTRAL[theme] || NEUTRAL.light;
  }

  // One step darker than the table cell border (--border-medium-dark: stone-350
  // / gb-dark3 / nord3) so the outline separates cleanly against the light
  // 'Other' grey. Outlines donut slices and bar segments.
  const BORDER = {
    light: "oklch(83.5% 0 none)",
    dark: "oklch(0.482 0.018 61)",
    cosmic: "oklch(0.452 0.035 264)",
    kosmic: "oklch(0.452 0.035 264)",
    "nord-light": "oklch(0.815 0.015 250)",
    prism: "oklch(0.786 0.007 269)",
    "prism-dark": "oklch(0.24 0.004 286)",
    basic: "oklch(0.852 0.014 234)",
    paper: "oklch(0.822 0.03 88)",
    genmaicha: "oklch(0.756 0.041 82.3)",
    everforest: "oklch(0.431 0.017 232)",
  };

  function border(theme) {
    return BORDER[theme] || BORDER.light;
  }

  return { make, axes, neutral, border };
})();
