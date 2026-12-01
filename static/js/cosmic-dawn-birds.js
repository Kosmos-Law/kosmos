/* The birds that cross the dawn (Cosmic's light side under its sky,
   cosmic-dawn.css). Each bird is a small 3D model, a body of spheres along
   a spine (tail, rump, breast, neck, head, bill) and two wings jointed at
   the shoulder and the wrist, posed every frame and seen from below at an
   angle, then filled flat as a silhouette. So what shows is what a bird
   overhead shows: the M of the wings, folding and opening, turning as the
   bird turns.

   The wingbeat is a bird's, not a hinge's. The downstroke takes a little
   longer than the upstroke. The hand follows the arm a beat behind and
   swings further. On the upstroke the wrist bends and the hand sweeps
   back and folds in, and on the downstroke the wing opens out to its full
   span. The body rides up a little as the wings come down.

   Two kinds take turns, a crossing every 12 minutes: a skein of geese in
   an uneven V, long necks out, beating steadily, each bird slipping a
   little in its place; and a few gulls, the crooked wing of a gull,
   flapping in bouts and gliding between. They fly in from beyond one side
   of the window and out past the other.

   The crossings keep the wall clock, not the page's: the page can change
   under a crossing and the birds fly on where they were. They fly only
   while the dawn moves (data-sky="dawn", data-sky-motion="on", and no
   reduced motion asked for); otherwise nothing is drawn, and between
   crossings nothing runs at all. window.cosmicDawnBirds.fly("goose" or
   "gull") sends a crossing over now, for a look. */
(() => {
  const root = document.documentElement;
  const canvas = document.querySelector(".cosmic-dawn-birds");
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext("2d");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

  const CYCLE = 720; // seconds between crossings
  const START = 160; // into the cycle, so they fall between the other passers

  /* The two kinds. Lengths are in half-spans (a wing, shoulder to tip, is
     about 1). spine: [x along the body, height, radius]. Angles in
     degrees: dihedral is the wing's rest above level, sweep how far the
     hand is swept back at rest. */
  const KINDS = {
    goose: {
      spine: [
        [-0.6, 0.0, 0.018],
        [-0.46, 0.0, 0.07],
        [-0.22, 0.0, 0.11],
        [0.06, 0.0, 0.115],
        [0.24, 0.01, 0.075],
        [0.42, 0.02, 0.042],
        [0.6, 0.03, 0.036],
        [0.72, 0.035, 0.05],
        [0.83, 0.03, 0.02],
      ],
      tail: { root: -0.44, tip: -0.64, rootHalf: 0.05, tipHalf: 0.075 },
      shoulder: 0.02,
      arm: 0.44,
      hand: 0.6,
      rootChord: 0.34,
      wristChord: 0.27,
      tipChord: 0.07,
      dihedral: 4,
      handDroop: 0,
      sweep: 8,
      amp: 34,
      handAmp: 1.3,
      freq: 2.7,
      ink: [0.33, 0.03, 262],
    },
    gull: {
      spine: [
        [-0.42, 0.0, 0.02],
        [-0.3, 0.0, 0.055],
        [-0.08, 0.0, 0.085],
        [0.1, 0.005, 0.08],
        [0.24, 0.015, 0.06],
        [0.33, 0.02, 0.05],
        [0.42, 0.015, 0.016],
      ],
      tail: { root: -0.3, tip: -0.47, rootHalf: 0.05, tipHalf: 0.085 },
      shoulder: 0.06,
      arm: 0.4,
      hand: 0.66,
      rootChord: 0.24,
      wristChord: 0.2,
      tipChord: 0.045,
      dihedral: 14,
      handDroop: -22,
      sweep: 26,
      amp: 28,
      handAmp: 1.2,
      freq: 2.9,
      ink: [0.42, 0.028, 258],
    },
  };

  // A small seeded generator, so a crossing is the same on every page
  function rng(seed) {
    let s = seed >>> 0 || 1;
    return () => {
      s ^= s << 13;
      s >>>= 0;
      s ^= s >>> 17;
      s ^= s << 5;
      s >>>= 0;
      return s / 4294967296;
    };
  }

  const rad = (d) => (d * Math.PI) / 180;
  const mix = (a, b, t) => a + (b - a) * t;
  const smooth = (t) => t * t * (3 - 2 * t);

  /* The stroke. p runs 0..1 from the top of the stroke; the downstroke
     takes the first 56%. Returns the position along a plain cycle, so a
     cosine of it is 1 at the top and -1 at the bottom. */
  const DOWN = 0.56;
  function warp(p) {
    p -= Math.floor(p);
    return p < DOWN ? (p / DOWN) * 0.5 : 0.5 + ((p - DOWN) / (1 - DOWN)) * 0.5;
  }

  /* A wing's pose for a stroke phase, blended toward the glide pose by g
     (0 flapping, 1 gliding): the arm's angle above level, the hand's, how
     far each is swept back, and how far the hand has folded in. */
  function pose(kind, phase, g) {
    const q = warp(phase);
    const c = Math.cos(2 * Math.PI * q);
    const qh = warp(phase - 0.09);
    const ch = Math.cos(2 * Math.PI * qh);
    // How far into the upstroke: 0 on the downstroke, 1 at its middle
    const up = q > 0.5 ? Math.sin(Math.PI * (q - 0.5) * 2) : 0;
    const flap = {
      arm: rad(kind.dihedral + kind.amp * c),
      hand: rad(kind.dihedral + kind.handDroop * 0.5 + kind.amp * kind.handAmp * ch),
      armSweep: rad(2 + 10 * up),
      handSweep: rad(kind.sweep + 38 * up),
      fold: 0.22 * up,
      bob: 0.05 * Math.sin(2 * Math.PI * q),
    };
    if (!g) return flap;
    const glide = {
      arm: rad(kind.dihedral + 3),
      hand: rad(kind.dihedral + kind.handDroop),
      armSweep: rad(4),
      handSweep: rad(kind.sweep + 6),
      fold: 0,
      bob: 0,
    };
    const out = {};
    for (const k in flap) out[k] = mix(flap[k], glide[k], g);
    return out;
  }

  /* One bird, drawn. m maps a point of the bird's own frame (x forward,
     y up, z to its right) to the canvas: the bird's turn, then the view
     from below, then its place and size. */
  function drawBird(kind, p, m, ink) {
    const P = (x, y, z) => [
      m.x + m.s * (m.a[0] * x + m.a[1] * y + m.a[2] * z),
      m.y - m.s * (m.b[0] * x + m.b[1] * y + m.b[2] * z),
    ];
    ctx.fillStyle = ink;
    ctx.strokeStyle = ink;
    ctx.lineJoin = "round";
    ctx.lineWidth = m.line;

    const poly = (pts) => {
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    };

    const bob = p.bob;

    // The wings, each from the shoulder out to the wrist and the tip
    for (const side of [1, -1]) {
      const dir = (angle, sweep) => [
        -Math.sin(sweep) * Math.cos(angle),
        Math.sin(angle),
        side * Math.cos(sweep) * Math.cos(angle),
      ];
      // Back along the chord, square to the span in the level
      const back = (sweep) => [-Math.cos(sweep), 0, -side * Math.sin(sweep)];
      const S = [kind.shoulder, bob + 0.02, side * 0.05];
      const da = dir(p.arm, p.armSweep);
      const W = [S[0] + da[0] * kind.arm, S[1] + da[1] * kind.arm, S[2] + da[2] * kind.arm];
      const dh = dir(p.hand, p.handSweep);
      const reach = kind.hand * (1 - p.fold);
      const T = [W[0] + dh[0] * reach, W[1] + dh[1] * reach, W[2] + dh[2] * reach];
      const ca = back(p.armSweep * 0.5);
      const ch = back(p.handSweep);
      const at = (o, d, k) => [o[0] + d[0] * k, o[1] + d[1] * k, o[2] + d[2] * k];
      const pts = [
        at(S, [1, 0, 0], 0.07),
        at(W, [1, 0, 0], 0.035),
        T,
      ];
      // The hand's trailing edge, the primaries narrowing to the tip
      for (const f of [0.82, 0.58, 0.32]) {
        const along = at(W, dh, reach * f);
        pts.push(at(along, ch, mix(kind.wristChord, kind.tipChord, f)));
      }
      pts.push(at(W, ca, kind.wristChord));
      // The secondaries, a little fuller between wrist and body
      const mid = at(S, da, kind.arm * 0.5);
      pts.push(at(mid, ca, mix(kind.rootChord, kind.wristChord, 0.5) * 1.06));
      pts.push(at(S, [-1, 0, 0], kind.rootChord));
      poly(pts.map((v) => P(v[0], v[1], v[2])));
    }

    // The tail, a short fan
    const t = kind.tail;
    poly([
      P(t.root, bob, t.rootHalf),
      P(t.tip, bob, t.tipHalf),
      P(t.tip - 0.02, bob, 0),
      P(t.tip, bob, -t.tipHalf),
      P(t.root, bob, -t.rootHalf),
    ]);

    // The body: a sphere at each point of the spine, joined to the next
    const pts = kind.spine.map(([x, y, r]) => {
      const q = P(x, y + bob, 0);
      return [q[0], q[1], r * m.s];
    });
    ctx.beginPath();
    for (let i = 0; i < pts.length; i++) {
      const [x, y, r] = pts[i];
      ctx.moveTo(x + r, y);
      ctx.arc(x, y, r, 0, Math.PI * 2);
    }
    ctx.fill();
    for (let i = 0; i < pts.length - 1; i++) {
      const [x1, y1, r1] = pts[i];
      const [x2, y2, r2] = pts[i + 1];
      const dx = x2 - x1;
      const dy = y2 - y1;
      const len = Math.hypot(dx, dy) || 1;
      const nx = -dy / len;
      const ny = dx / len;
      ctx.beginPath();
      ctx.moveTo(x1 + nx * r1, y1 + ny * r1);
      ctx.lineTo(x2 + nx * r2, y2 + ny * r2);
      ctx.lineTo(x2 - nx * r2, y2 - ny * r2);
      ctx.lineTo(x1 - nx * r1, y1 - ny * r1);
      ctx.closePath();
      ctx.fill();
    }
  }

  /* A crossing, made from its seed: the kind, which way, how high, the
     birds and where each keeps in the flock, and (for gulls) when each
     flaps and when it glides. */
  function makeCrossing(seed, kindName) {
    const r = rng(seed * 2654435761);
    const name = kindName || (seed % 2 ? "gull" : "goose");
    const kind = KINDS[name];
    const goose = name === "goose";
    const dir = r() < 0.5 ? 1 : -1;
    const birds = [];
    if (goose) {
      // An uneven V: the leader at the point, a longer arm and a shorter
      const left = 2 + Math.floor(r() * 3);
      const right = 1 + Math.floor(r() * 3);
      birds.push({ off: [0, 0, 0] });
      for (let k = 1; k <= Math.max(left, right); k++) {
        if (k <= left) birds.push({ off: [-2.3 * k, 0.05 * k, -1.8 * k] });
        if (k <= right) birds.push({ off: [-2.3 * k, 0.05 * k, 1.8 * k] });
      }
    } else {
      const n = 2 + Math.floor(r() * 3);
      for (let i = 0; i < n; i++) {
        birds.push({ off: i ? [-(1.5 + r() * 6), (r() - 0.5) * 2.5, (r() - 0.5) * 9] : [0, 0, 0] });
      }
    }
    const duration = goose ? 15 + r() * 3 : 14 + r() * 3;
    for (const b of birds) {
      b.freq = kind.freq * (0.94 + r() * 0.12);
      b.phase = r();
      // A slow wander about its place, a few sine waves of its own
      b.wander = [0, 1, 2].map(() => ({
        a: (goose ? 0.35 : 1.1) * (0.5 + r()),
        f: 0.07 + r() * 0.12,
        p: r() * Math.PI * 2,
      }));
      if (!goose) {
        // Bouts: so many beats, then a glide, over and over
        b.bouts = [];
        let t = -r() * 3;
        while (t < duration + 2) {
          const beats = 3 + Math.floor(r() * 5);
          const flapEnd = t + beats / b.freq;
          b.bouts.push({ from: t, flapEnd, to: flapEnd + 1.2 + r() * 2.4 });
          t = b.bouts[b.bouts.length - 1].to;
        }
      }
    }
    return {
      name,
      kind,
      birds,
      dir,
      duration,
      // Heading a little toward us or away, so the V opens to the eye;
      // seen from below, that tilts their way across the window up or
      // down, and they fly that way (frame), so the turn is kept small
      // enough that they cross the window rather than leave by its top
      yaw: (dir > 0 ? 0 : Math.PI) + dir * rad(goose ? 12 + r() * 10 : (r() < 0.5 ? -1 : 1) * (8 + r() * 10)),
      // How steeply we look up at them: gulls a little more from beneath,
      // which shows their long wings, not so steeply that the wings hide
      // which way the body faces
      elevation: rad(goose ? 30 + r() * 8 : 34 + r() * 8),
      // Where they are halfway across, down the window
      mid: 0.42 + r() * 0.2,
      // Half a wingspan, in pixels on a wide window: far off
      size: goose ? 7.5 + r() * 2 : 8.75 + r() * 2,
    };
  }

  // Where a gull is in its bouts at time t: its stroke phase, and how far
  // it has settled into a glide
  function gullStroke(b, t) {
    for (const bout of b.bouts) {
      if (t < bout.from || t >= bout.to) continue;
      if (t < bout.flapEnd) return { phase: (t - bout.from) * b.freq, glide: 0 };
      return { phase: 0, glide: smooth(Math.min(1, (t - bout.flapEnd) / 0.35)) };
    }
    return { phase: t * b.freq, glide: 0 };
  }

  let width = 0;
  let height = 0;
  let dpr = 1;
  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    if (current) current.crossing.view = null;
  }

  /* The canvas is only as big as the flock, and rides across the window
     with it, moved by the compositor (a transform), so each frame redraws
     a small patch, not the whole window: a window-sized canvas, redrawn
     sixty times a second at twice the pixels, is more than a browser
     compositing without the graphics card can keep up with, and the
     birds hitch. The patch is set at whole device pixels, and what is
     left over goes into the drawing, so the birds glide by fractions of
     a pixel and stay sharp. */
  function view(c) {
    if (c.view) return c.view;
    const s0 = c.size * dpr * Math.min(1, Math.max(0.75, width / 1400));
    const cos = Math.cos(c.yaw);
    const sin = Math.sin(c.yaw);
    const SIN_E = Math.sin(c.elevation);
    const COS_E = Math.cos(c.elevation);
    // The bird's frame turned to its heading (about the vertical), then
    // seen from below: rows give the canvas's across and up
    const turn = (x, y, z) => [x * cos - z * sin, y, x * sin + z * cos];
    const ex = turn(1, 0, 0);
    const ey = turn(0, 1, 0);
    const ez = turn(0, 0, 1);
    const a = [ex[0], ey[0], ez[0]];
    const b = [
      ex[1] * COS_E + ex[2] * SIN_E,
      ey[1] * COS_E + ey[2] * SIN_E,
      ez[1] * COS_E + ez[2] * SIN_E,
    ];
    // The patch: every bird's place, with room for its wander and its
    // wings, about the flock's centre
    let x0 = Infinity;
    let x1 = -Infinity;
    let y0 = Infinity;
    let y1 = -Infinity;
    for (const bird of c.birds) {
      const reach = 1.8 + bird.wander.reduce((sum, k) => sum + k.a, 0);
      const sx = a[0] * bird.off[0] + a[1] * bird.off[1] + a[2] * bird.off[2];
      const sy = b[0] * bird.off[0] + b[1] * bird.off[1] + b[2] * bird.off[2];
      x0 = Math.min(x0, sx - reach);
      x1 = Math.max(x1, sx + reach);
      y0 = Math.min(y0, -sy - reach);
      y1 = Math.max(y1, -sy + reach);
    }
    const k = s0 * 1.15;
    const box = {
      left: Math.floor(x0 * k) - 2,
      top: Math.floor(y0 * k) - 2,
      w: Math.ceil((x1 - x0) * k) + 4,
      h: Math.ceil((y1 - y0) * k) + 4,
    };
    canvas.width = box.w;
    canvas.height = box.h;
    canvas.style.width = `${box.w / dpr}px`;
    canvas.style.height = `${box.h / dpr}px`;
    c.view = { s0, a, b, turn, box };
    return c.view;
  }

  function frame(c, t) {
    const { s0, a, b, turn, box } = view(c);
    const u = t / c.duration;

    // Their way across the window is the way they face: the bird's
    // forward, seen from below (canvas y runs down). The flock goes along
    // that line, through its midpoint halfway through, from beyond one
    // side to beyond the other.
    const fx = a[0];
    const fy = -b[0];
    const margin = Math.max(s0 * 16, box.w, box.h);
    const run = (width * dpr + margin * 2) / Math.abs(fx);
    const cx = (width * dpr) / 2 + fx * run * (u - 0.5);
    const cy = c.mid * height * dpr + fy * run * (u - 0.5);

    // The patch to the whole device pixel; the rest into the drawing
    const px = Math.floor(cx + box.left);
    const py = Math.floor(cy + box.top);
    canvas.style.transform = `translate3d(${px / dpr}px, ${py / dpr}px, 0)`;
    ctx.clearRect(0, 0, box.w, box.h);
    const ox = cx - px;
    const oy = cy - py;

    for (const bird of c.birds) {
      const w = bird.wander.map((k) => k.a * Math.sin(k.f * 2 * Math.PI * t + k.p));
      const o = [bird.off[0] + w[0], bird.off[1] + w[1] * 0.4, bird.off[2] + w[2]];
      const sx = a[0] * o[0] + a[1] * o[1] + a[2] * o[2];
      const sy = b[0] * o[0] + b[1] * o[1] + b[2] * o[2];
      // Nearer birds (toward us) a little larger and darker; farther ones
      // smaller and paler, into the sky
      const depth = turn(o[0], o[1], o[2])[2];
      const near = Math.max(-1, Math.min(1, depth / 8));
      const s = s0 * (1 + near * 0.12);
      const haze = 0.18 - near * 0.14;
      const ink = `oklch(${mix(c.kind.ink[0], 0.82, haze).toFixed(3)} ${c.kind.ink[1]} ${c.kind.ink[2]})`;
      const stroke =
        c.name === "gull" ? gullStroke(bird, t) : { phase: t * bird.freq + bird.phase, glide: 0 };
      const p = pose(c.kind, stroke.phase, stroke.glide);
      drawBird(c.kind, p, { x: ox + sx * s0, y: oy - sy * s0, s, a, b, line: 0.6 * dpr }, ink);
    }
  }

  /* ?birds in the address: a preview, for a look at them on a real
     page. A crossing at once, and then one after another, the kinds in
     turn, for as long as the page is open. */
  const preview = new URLSearchParams(location.search).has("birds");
  let previewCount = 0;

  let raf = 0;
  let timer = 0;
  let current = null; // { crossing, start (performance.now ms at its t=0) }

  const moving = () =>
    root.getAttribute("data-sky") === "dawn" &&
    root.getAttribute("data-sky-motion") === "on" &&
    !reduced.matches;

  function stop() {
    cancelAnimationFrame(raf);
    clearTimeout(timer);
    raf = 0;
    timer = 0;
    current = null;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  }

  function loop(now) {
    if (!current) return;
    const t = (now - current.start) / 1000;
    if (t > current.crossing.duration) {
      current = null;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      schedule();
      return;
    }
    frame(current.crossing, t);
    raf = requestAnimationFrame(loop);
  }

  function fly(crossing, t) {
    cancelAnimationFrame(raf);
    clearTimeout(timer);
    current = { crossing, start: performance.now() - t * 1000 };
    raf = requestAnimationFrame(loop);
  }

  // By the wall clock: in a crossing now, join it where it is; otherwise
  // wait for the next
  function schedule() {
    stop();
    if (!moving() || document.hidden) return;
    if (preview) {
      const kind = previewCount++ % 2 ? "gull" : "goose";
      const crossing = makeCrossing(Math.floor(Math.random() * 1e6), kind);
      timer = setTimeout(() => fly(crossing, 0), previewCount === 1 ? 300 : 1500);
      return;
    }
    const now = Date.now() / 1000;
    const n = Math.floor(now / CYCLE);
    const into = now - n * CYCLE - START;
    const crossing = makeCrossing(n);
    if (into >= 0 && into < crossing.duration) {
      fly(crossing, into);
      return;
    }
    const wait = into < 0 ? -into : CYCLE - into;
    timer = setTimeout(schedule, wait * 1000 + 50);
  }

  resize();
  window.addEventListener("resize", resize);
  document.addEventListener("visibilitychange", schedule);
  reduced.addEventListener?.("change", schedule);
  new MutationObserver(schedule).observe(root, {
    attributes: true,
    attributeFilter: ["data-sky", "data-sky-motion"],
  });
  schedule();

  window.cosmicDawnBirds = {
    fly(kind) {
      if (!moving()) return false;
      fly(makeCrossing(Math.floor(Math.random() * 1e6), kind === "gull" ? "gull" : "goose"), 0);
      return true;
    },
    // One still frame of a crossing, t seconds in (size, if given, in
    // pixels a half-span), for a close look; returns its length
    at(kind, t, seed = 1, size) {
      stop();
      const c = makeCrossing(seed, kind === "gull" ? "gull" : "goose");
      if (size) c.size = size;
      frame(c, t);
      return c.duration;
    },
  };
})();
