# CSS theming (light and dark)

Theming is **token-first**, with **co-located structural overrides**.

There are **three themes** in Appearance, resolved before first paint by
`static/js/theme-boot.js` (loaded in `<head>` by every page that carries
the themes; `theme.js` builds the settings and the favicon on it). Each
puts a `data-theme` on `<html>`, and the Genmaicha look adds
`data-look="genmaicha"`:

| Setting | Light side | Dark side |
| --- | --- | --- |
| Genmaicha, shown as Paper (the default) | `genmaicha` | `dark` (Paper at night) |
| Cosmic | none | `cosmic`, or `kosmic` under the night sky |
| Prism | `prism` | `dark` marked `data-look="prism"` |

Paper and Prism follow the device unless this device is held to one
side: Appearance's **Light or dark** (Adapt, Light, Dark), kept in
`localStorage` as `scheme`. Cosmic is dark only, and can stand under the
landing page's night sky: **Sky** (Off, Still, Animated), kept as `sky`.
On, the theme is `kosmic` and `<html>` carries `data-sky="night"`; Still
sets `data-sky-motion="off"`. Under the moving night sky, **Aurora** (On,
Off), kept as `aurora`, sets `data-sky-aurora` (not `data-aurora`, which marks the aurora's own display for `kosmic-aurora.js`); off, `kosmic.css` hides the
aurora and `kosmic-aurora.js` stops drawing it. The setting itself is
also put on `<html>` as `data-theme-setting`, which `settings.css` reads
to show Light or dark only under Paper and Prism, and Sky only under
Cosmic.

**Every theme but Prism wears one look, Genmaicha's.** After the Booklist app: two
grounds only, the page and a lighter card; one line, at full strength
round a thing and a little over half between its rows. What tokens
cannot reach is in `static/css/genmaicha.css`, one file for the whole
look (headings, heads and form labels at 500, never bold, names in tables
in the ink, a lit switch turned inside out, the finishing button filled,
dialogs without rules across them, tick boxes drawn in the theme's
colours; the open page is a tab, and the tabs stack). It is scoped to
the look and draws in the look's own names: `--genmaicha-page`, `-card`,
`-line`, `-ink`, `-muted`, `-green` (what acts: links, the finishing
button, today) and `-mark` (what is chosen: ticks, switches, the sorted
column, selection). The block `[data-theme="genmaicha"]` in `colors.css`
builds the semantic tokens from those sources for Paper's light side; the
dark blocks say what the sources are by night:

- **Genmaicha**: Booklist's warm paper (the `--paper-*` ladder in
  `palette.css`), a warm ink, one muted green that is the mark as well
  and takes over the violet steps. Its dark side is Paper at night:
  not a theme of its own but `data-theme="dark"` marked
  `data-look="genmaicha"`, so it takes every dark rule there is, and
  `[data-theme="dark"][data-look="genmaicha"]` repoints the `--gb-*` ramp
  (Gruvbox by default) at Paper's night palette, `--paper-night-*` in
  `palette.css`, as Cosmic's points it at Nord: warm charcoal grounds at
  the day's low chroma, a parchment ink, the day's green lifted to
  read on dark, and the day's brick, gold and amber softened. Charts read
  it as `dark` (`chart-palette.js`). Before 2026-12-04 it was Gruvbox
  itself.
- **Cosmic**: the look in Nord's dark colours, cosmic marked
  `data-look="genmaicha"`: the dark block
  `:is([data-theme="dark"], [data-theme="cosmic"], [data-theme="kosmic"])[data-look="genmaicha"]`
  is drawn in the `--gb-*` ramp, which cosmic already repoints onto
  Nord, so only the ink and the tick are its own. Sky or none, it has two
  colours: the frost cyan of the links for names in tables and the
  Contacts rail, and a pink (`--nord15-bright`) for what is open or
  chosen, in line and letter with no wash, the open page a pill (the
  pill rules in `genmaicha.css` name `cosmic` and `kosmic`). Under the
  night sky (`kosmic`) the page is Polar Night let through, and the bars
  and sidebar a little less, so the sky shows round what stands on it.
  Tables are one wash with clear cells, and cards the same wash
  (`--genmaicha-card-wash`), so it shows through them too,
  and what is open, chosen or on (the open tab's name, the sort chip,
  selection washes and ticks, a switch that is on, through
  `--genmaicha-mark`, `--selected-color` and `--genmaicha-on*`) is in
  Kosmic's pink (`--nord15-bright`, Nord15 pushed brighter).
  The open page in the top bar and the tab rows is a pill in that
  pink's wash, as under the old Kosmic, not Genmaicha's raised tab
  (`genmaicha.css`, the `&[data-theme="kosmic"]` rules at its end),
  in a row ruled above and below; a chosen button in a group is rounded
  on its own, and nothing open or chosen is set bold, the pink being
  the emphasis.

**Prism is Jira today.** A light theme after the Atlassian Design
System's 2025 palette (the `--prism-*` ramps in `palette.css`, each with
the hex it came from). Its block in `colors.css` first repoints Kosmos's
ramps onto Jira's (the stone ladder onto the near-neutral greys, the
violet accent and the blue onto the one interactive blue, the lime onto
the green, the rest hue for hue), so components that reach a ramp step
directly follow, then sets the roles: white grounds, a `#F8F8F8` table
head, one `#DDDEE1` hairline, a `#292A2E` ink, and 6px and 8px corners
(`--radius-sm`, `--radius-md`). `static/css/prism.css` holds what tokens
cannot reach, together as `genmaicha.css` does: Inter (self-hosted in
`static/fonts/inter`, fetched only under Prism), 500 headings and table
heads in the grey, no ground under a bar's link on hover, the place you are underlined in the blue (a left edge
in the vertical sidebar), and the save button filled blue. An earlier
Prism (2026-11-08, on a token-layer refactor that never landed) is kept
on the local branch `archive/prism-theme`.

**Prism's dark side is Jira's dark mode.** Like Genmaicha's, it is the
dark theme (`data-theme="dark"`) marked with its look
(`data-look="prism"`), so it takes every dark structural rule and
`prism.css` (scoped to `:is([data-theme="prism"], [data-look="prism"])`)
on both sides. Its block in `colors.css`,
`[data-theme="dark"][data-look="prism"]`, repoints the `--gb-*` ramp onto
the `--prism-dark-*` roles in `palette.css` (Atlassian's dark tokens,
each with its hex) and sets the roles as by day: one near-black ground,
a step up for a table's head and a hover, one hairline, a soft light
ink, and the light blue (`#669DF1`) for everything that acts or is
chosen, its primary and save buttons under the dark ink as Jira's
Create. Charts read it as `prism-dark` (`activity-chart.js`). A device
already on Prism when it gained a dark side was held to light, once
(`theme-version` 5).

**Cosmic and kosmic are the dark theme structurally.** They share the
dark token block and every dark structural rule, and only repoint the
`--gb-*` ramp (theme blocks in `colors.css`, palettes in `palette.css`).
Consequence: every "dark" selector is scoped to **all three** themes as
`:is([data-theme="dark"], [data-theme="cosmic"], [data-theme="kosmic"])`.
When you add a new dark structural rule, use that `:is(...)` selector so
all the darks stay in sync.

**The lights are the light theme structurally.** They inherit every
`:root` (light) default and their blocks in `colors.css` only repoint
colour tokens. Light structural rules are the unscoped defaults, so they
get them for free. `:root`'s token set (the retired Matcha's) is still
the default, and `data-theme="light"` re-applies it on a subtree as a
light island inside a dark page (the viewer's highlight cards); no
setting resolves to it. Scope to
`:is([data-theme="genmaicha"], [data-theme="prism"])`
(or the subset that needs it) when a light rule must not reach the darks.

Retired 2026-12-04: **Matcha** (`matcha`) and Cosmic's light side
(`nord-light`, with its dawn sky, `cosmic-dawn.css` and the birds),
leaving three themes to keep up; `theme-version` 6. Retired 2026-12-01:
`basic` (formerly `oxford`), `paper`, `everforest`,
Gruvbox as a theme of its own, Matcha's gradient, **Auto**, and Kosmic
as a theme of its own (now Cosmic with the sky; Nord took the name
Cosmic). Earlier:
`sky`, `kosmos`, `kosmos-dark`, `latte`, `mocha`, `everforest-light`,
`letterhead`, `matcha-mist`, `matcha-lavender`. `theme-boot.js` moves
any stored value to the nearest theme and side (Matcha and the old
lights to Paper's light side, Auto to Paper, the warm darks to Paper's
dark, `nord`, `nord-light`, `kosmic` and a pre-rename `cosmic` to
Cosmic) and carries the old `genmaicha-scheme` over to `scheme`. A
stored `cosmic` is ambiguous (the old Nord dark, or the new setting), so
the old reading is applied once per device, marked by `theme-version`.

**Kosmic is cosmic plus the sky.** It shares cosmic's Nord ramp block
and, as Cosmic's dark side, the look; `[data-theme="kosmic"][data-look="genmaicha"]`
lets the page through. The sky itself is `templates/components/kosmic-sky.html`
(included by `base.html`, hidden under every other theme) and
`static/css/kosmic.css`. The markup and the images in
`static/images/kosmic/` are generated from the landing page's
`Sky.astro` by `scripts/build-kosmic-sky.mjs`; rerun it when that sky
changes rather than editing the output.

The rules that let the sky through (clear bars, the raised open tab)
are keyed on `data-sky` in `genmaicha.css`, not on a theme.

All theme colour variables are authored in **oklch** (`palette.css` ramps and
any literal colours in `colors.css` theme blocks): no hex. Derivation
formulas (`color-mix`) and component styles consume tokens as before.

- **Tokens are the primary mechanism.** `static/css/colors.css` defines every
  semantic token in `:root` (light values) and re-defines the same tokens in a
  single `:is([data-theme="dark"], [data-theme="cosmic"], [data-theme="kosmic"]) { … }` block (dark
  `gb-*` values). Component stylesheets consume `var(--token)` and are
  theme-agnostic: they flip automatically when the tokens change underneath
  them.

- **When dark only needs a different value → change a token.** Add or repoint
  the token in the `[data-theme="dark"]` block of `colors.css`. Do not write a
  scoped rule for a plain colour swap.

- **When dark needs a structurally different rule → scoped + co-located.**
  Some changes can't be a value swap because the colour moves to a *different
  property* (e.g. filled → outline buttons/badges: background drops out and the
  hue moves onto border + text; or task accent rails vs row fills). Those need a
  real rule. Put it in a `[data-theme="dark"] .component { … }` block at the
  **bottom of that component's own CSS file**, under a `Dark mode —` comment
  header. Keep the **colour decision in a token** (see the `--label-*-line`
  tokens for an example) and only the **structural rule** in the component.

- **Tokens are for decisions; derivations are for relationships.** A colour
  someone *chose* (link hue, selection wash, urgency) is a per-theme token.
  A colour that exists only in service of another colour (the border of a
  fill, the focus ring of an accent, a hover step) is a `color-mix()`
  formula off its source. Formulas cannot forget a theme, which is how
  fixed button borders rotted invisibly in eight themes. Current
  derivations: `--focus-ring` (accent normalized to mid-tone),
  `--field-focus` (ring diluted toward the field ground), the focus halo,
  and the modal button borders (fill mixed 20% toward `--color-darker`:
  darkens in light themes, lightens in dark ones). A theme may still
  override a derived value with a scoped rule as an escape hatch.

- **The brand is a two-token gradient.** The sidebar wordmark and kappa, the
  mobile topbar wordmark, the auth-card wordmark, and the painted favicon
  all run from `--brand-grad-from` to `--brand-grad-to`. The leading (left)
  end is `--brand-ink`, the stronger colour (set once in `:root`); the far
  end is the per-theme decision: each light block sets `--brand-grad-to`,
  and the darks get it by repointing `--gb-bright-yellow`. A new theme must
  set it (or set it to `var(--brand-ink)` for a flat brand), or it inherits
  `:root`'s violet. The inline cuts fill from the shared SVG gradients in
  `templates/components/kosmos-brand-gradients.html`. The favicon is painted
  by `theme.js` on every page that carries `data-favicon`, the logged-out
  and error pages included; on dev (`data-favicon="brand-dev"`) `--nord11`
  red leads the gradient in place of the brand ink.

- **Do not create a monolithic `dark.css`.** Co-location keeps each component's
  light and dark story in one file. The only thing centralized is the token
  block in `colors.css`.

Files with co-located dark (shared by all three darks) blocks include `buttons.css`,
`badges.css`, `sidebar.css`, `detail.css`, `interface.css`, `viewer.css`,
`apps/tasks.css`, `apps/calendar.css`, `apps/matters.css`,
`apps/ai.css`, `apps/case/highlights.css`. Grep
`:is([data-theme="dark"], [data-theme="cosmic"], [data-theme="kosmic"])` for the authoritative list.

Related: never use a new `font-size` below `1rem`. The smaller sizes
already in the stylesheets are deliberate exceptions (the calendar's month
event chips, `.btn-sm`, badges and other dense chrome). Leave them as they
are; do not raise them to the floor.
