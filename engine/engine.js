/* JS port of engine.py (same equations, same order). Runs in browser, Web Worker, and Node.
   Cross-checked against Python by tests/crosscheck.py. */
(function (root) {
  "use strict";

  function frameMass(diamIn, C, cat) {
    const dmm = diamIn * 25.4;
    const diag = Math.max(C.frame_ref_diag_mm, Math.ceil(C.prop_clearance_factor * dmm / 10.0) * 10);
    return { diag, mass: cat.other.frame * diag / C.frame_ref_diag_mm };
  }

  function configs(cat) {
    const combos = Object.keys(cat.bench).sort();
    const bats = Object.keys(cat.batteries).sort();
    const out = [];
    // same order as Python: itertools.product(sorted bench keys (motor,prop) tuples), sorted batteries)
    combos.sort((a, b) => { const [ma, pa] = a.split("|"), [mb, pb] = b.split("|"); return ma < mb ? -1 : ma > mb ? 1 : pa < pb ? -1 : pa > pb ? 1 : 0; });
    for (const k of combos) for (const b of bats) {
      const [m, p] = k.split("|");
      out.push({ motor: m, prop: p, battery: b, id: `${m}+${p}+${b}` });
    }
    return out;
  }

  function massBudget(cfg, mission, cat, C) {
    const mo = cat.motors[cfg.motor], pr = cat.props[cfg.prop], ba = cat.batteries[cfg.battery];
    const fr = frameMass(pr.diam_in, C, cat);
    const fixed = C.fixed_masses.reduce((s, k) => s + cat.other[k], 0);
    const payload = mission.payload.reduce((s, k) => s + cat.other[k], 0);
    const drop = mission.drop_at_target.reduce((s, k) => s + cat.other[k], 0);
    const takeoff = 4 * (mo.mass_g + pr.mass_g) + ba.mass_g + fr.mass + fixed + payload;
    const aux = C.fixed_masses.concat(mission.payload).reduce((s, k) => s + cat.other_power[k], 0);
    return { takeoff_g: takeoff, after_drop_g: takeoff - drop, frame_g: fr.mass, diag_mm: fr.diag, payload_g: payload, drop_g: drop, aux_W: aux };
  }

  function screen(cfg, mission, cat, C) {
    const mb = massBudget(cfg, mission, cat, C);
    const tab = cat.bench[cfg.motor + "|" + cfg.prop];
    const tmin = tab[0][0], tmax = tab[tab.length - 1][0];
    const tw = 4 * tmax / mb.takeoff_g;
    const info = Object.assign({}, mb, { tw, bench_tmin_g: tmin, bench_tmax_g: tmax });
    if (tw < C.min_thrust_to_weight) return { ok: false, reason: "thrust_to_weight", info };
    for (const m of [mb.takeoff_g, mb.after_drop_g]) {
      if (!(tmin <= m / 4 && m / 4 <= tmax)) return { ok: false, reason: "hover_outside_bench", info };
    }
    return { ok: true, reason: "", info };
  }

  function interp(x, xs, ys) {           // numpy.interp semantics (clamped)
    const n = xs.length;
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1];
    let i = 1; while (xs[i] < x) i++;
    const t = (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
    return ys[i - 1] + t * (ys[i] - ys[i - 1]);
  }

  function motorPowerW(cfg, cat, thrustG) {
    const tab = cat.bench[cfg.motor + "|" + cfg.prop];
    return interp(thrustG, tab.map(r => r[0]), tab.map(r => r[1]));
  }

  function commonFor(mission, C) {   // mission-level flight settings override the common ones
    const ov = mission.flight;
    return ov ? Object.assign({}, C, ov) : C;
  }

  function timing(mission, C) {
    C = commonFor(mission, C);
    const v = C.cmd_speed_mps, k = C.schedule_margin;
    const d = Math.hypot(mission.target_m[0], mission.target_m[1]);
    const Ta = (1 + k) * d / v, Tr = (1 + k) * d / v, Th = mission.hold_s;
    return { Ta, Tr, Th, H: Ta + Th + Tr };
  }

  function spec(mission, C) {
    const t = timing(mission, C), Ta = t.Ta, Tr = t.Tr, Th = t.Th, H = t.H;
    const P = n => ["pred", n];
    const cl = {};
    if (mission.spec_pattern === "reach-hold-return") {
      const hold = ["G", 0, Th, P("at_target")];
      const seq = ["F", 0, Ta, ["and", [hold, ["F", Th, Th + Tr, P("at_home")]]]];
      cl.reach = ["F", 0, Ta, P("at_target")];
      cl.hold = ["F", 0, Ta, hold];
      cl.return = seq;
      cl.reserve = ["G", 0, H, P("soc_ok")];
      cl.spec = ["and", [seq, cl.reserve]];
    } else {
      const link = ["and", [P("link_base"), P("link_fwd")]];
      cl.reach = ["F", 0, Ta, link];
      cl.hold = ["G", Ta, Ta + Th, link];
      cl.return = ["F", Ta + Th, Ta + Th + Tr, P("at_home")];
      cl.reserve = ["G", 0, H, P("soc_ok")];
      cl.spec = ["and", [cl.hold, cl.return, cl.reserve]];
    }
    return cl;
  }

  const G = 9.80665;
  function dragAreas(cfg, cat, C) {
    const D = C.drag, diag = frameMass(cat.props[cfg.prop].diam_in, C, cat).diag, s2 = Math.pow(diag / D.ref_diag_mm, 2);
    return [D.A_f_ref * s2, D.A_t_ref * s2];
  }
  function dragN(v, th, Af, At, C) { return 0.5 * C.rho * (Af * Math.cos(th) + At * Math.sin(th)) * (v * v + C.drag.j_mps * v); }
  function tiltFor(v, W, Af, At, C) {
    let th = Math.atan(dragN(v, 0, Af, At, C) / W);
    for (let i = 0; i < 30; i++) th = Math.atan(dragN(v, th, Af, At, C) / W);
    return th;
  }
  function maxAirspeed(W, Tmax, Af, At, C) {
    const thm = Math.min(C.tilt_max_deg * Math.PI / 180, Math.acos(Math.min(1, W / Tmax)));
    const A = Af * Math.cos(thm) + At * Math.sin(thm), K = 2 * W * Math.tan(thm) / (C.rho * A), j = C.drag.j_mps;
    return (-j + Math.sqrt(j * j + 4 * K)) / 2;
  }
  function leg(a, b, wx, wy, vcmd, vamax) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy);
    if (L === 0) return [0, 0, 0];
    const ux = dx / L, uy = dy / L, ax = vcmd * ux - wx, ay = vcmd * uy - wy, va = Math.hypot(ax, ay);
    if (va <= vamax) return [L, vcmd, va];
    const wpar = wx * ux + wy * uy, wperp2 = wx * wx + wy * wy - wpar * wpar;
    if (wperp2 >= vamax * vamax) return [L, 0, vamax];
    const vg = wpar + Math.sqrt(vamax * vamax - wperp2);
    return [L, vg >= 1.0 ? vg : 0, vamax];
  }

  function simulate(cfg, mission, cat, C, cap, wspd, wdir, pfac) {
    C = commonFor(mission, C);
    const t_ = timing(mission, C), vcmd = C.cmd_speed_mps;
    const mb = massBudget(cfg, mission, cat, C), ba = cat.batteries[cfg.battery];
    const E = cap * ba.Wh * 3600.0;
    const wx = wspd * Math.cos(wdir), wy = wspd * Math.sin(wdir);
    const [Af, At] = dragAreas(cfg, cat, C);
    const tab = cat.bench[cfg.motor + "|" + cfg.prop], TmaxN = 4 * tab[tab.length - 1][0] / 1000 * G;
    const Pof = (m, va) => { const W = m / 1000 * G, th = tiltFor(va, W, Af, At, C), Tg = (W / Math.cos(th)) / G * 1000; return pfac * 4 * motorPowerW(cfg, cat, Tg / 4) + mb.aux_W; };
    const vmaxOf = m => maxAirspeed(m / 1000 * G, TmaxN, Af, At, C);
    const home = [0, 0], tgt = mission.target_m;
    let m = mb.takeoff_g;
    const ops = mission.hold_mode === "absolute"
      ? [["goto", tgt], ["hold_until", t_.Ta + t_.Th], ["drop", mb.drop_g], ["goto", home]]
      : [["goto", tgt], ["hold", t_.Th], ["drop", mb.drop_g], ["goto", home]];
    const T = [0], X = [0], Y = [0], En = [0], Pw = [];
    let pos = [0, 0], t = 0, e = 0, dead = false;
    function advance(dur, pend, power) {
      if (dur <= 0) return;
      if (e + power * dur >= E) {
        const f = (E - e) / (power * dur);
        T.push(t + f * dur); X.push(pos[0] + f * (pend[0] - pos[0])); Y.push(pos[1] + f * (pend[1] - pos[1])); En.push(E); Pw.push(power);
        dead = true; return;
      }
      t += dur; e += power * dur; pos = pend;
      T.push(t); X.push(pos[0]); Y.push(pos[1]); En.push(e); Pw.push(power);
    }
    for (const [op, arg] of ops) {
      if (dead) break;
      const vamax = vmaxOf(m);
      if (op === "goto") {
        const [L, vg, va] = leg(pos, arg, wx, wy, vcmd, vamax);
        if (vg === 0) { advance(1e9, pos, Pof(m, Math.min(wspd, vamax))); break; }
        advance(L / vg, arg, Pof(m, va));
      } else if (op === "hold" || op === "hold_until") {
        const dur = op === "hold" ? arg : arg - t;
        if (wspd > vamax) { advance(1e9, pos, Pof(m, vamax)); break; }
        advance(dur, pos, Pof(m, wspd));
      } else if (op === "drop") m -= arg;
    }
    return { T, X, Y, En, E, dead, Pw };
  }

  function sample(bp, dt, H) {
    const K = Math.ceil(H / dt), n = K + 1;
    const x = new Float64Array(n), y = new Float64Array(n), soc = new Float64Array(n);
    const { T, X, Y, En, E, dead } = bp, last = T.length - 1;
    let j = 0;
    for (let k = 0; k < n; k++) {
      const tk = k * dt;
      while (j < last && T[j + 1] < tk) j++;
      let xi, yi, ei;
      if (tk >= T[last]) { xi = X[last]; yi = Y[last]; ei = En[last]; }
      else if (tk <= T[0]) { xi = X[0]; yi = Y[0]; ei = En[0]; }
      else {
        // numpy.interp: find segment with T[j] <= tk <= T[j+1]
        let jj = j; while (jj < last && T[jj + 1] < tk) jj++;
        const f = (tk - T[jj]) / (T[jj + 1] - T[jj]);
        xi = X[jj] + f * (X[jj + 1] - X[jj]); yi = Y[jj] + f * (Y[jj + 1] - Y[jj]); ei = En[jj] + f * (En[jj + 1] - En[jj]);
      }
      x[k] = xi; y[k] = yi; soc[k] = 1 - ei / E;
      if (dead && tk >= T[last]) soc[k] = 0;
    }
    return { x, y, soc, n };
  }

  function predicates(mission, C, s) {
    const r = C.radius_m, tx = mission.target_m[0], ty = mission.target_m[1], n = s.n;
    const out = { at_target: new Float64Array(n), at_home: new Float64Array(n), soc_ok: new Float64Array(n) };
    const relay = !!mission.forward_unit_m;
    let R = 0, fx = 0, fy = 0;
    if (relay) { out.link_base = new Float64Array(n); out.link_fwd = new Float64Array(n); R = mission.link_range_m; fx = mission.forward_unit_m[0]; fy = mission.forward_unit_m[1]; }
    const res = C.soc_reserve, X = s.x, Y = s.y, Z = s.soc, aT = out.at_target, aH = out.at_home, sO = out.soc_ok;
    for (let k = 0; k < n; k++) {
      const x = X[k], y = Y[k], dh = Math.sqrt(x * x + y * y);
      aT[k] = (r - Math.sqrt((x - tx) * (x - tx) + (y - ty) * (y - ty))) / r;
      aH[k] = (r - dh) / r;
      sO[k] = (Z[k] - res) / res;
      if (relay) {
        out.link_base[k] = (R - dh) / R;
        out.link_fwd[k] = (R - Math.sqrt((x - fx) * (x - fx) + (y - fy) * (y - fy))) / R;
      }
    }
    return out;
  }

  // out[i] = max/min over x[i+lo .. i+hi]; positions past the end hold the last value (monotone deque, exact)
  function windowOp(x, lo, hi, isMax) {
    const n = x.length, out = new Float64Array(n), m = n + hi + 1;
    const v = new Float64Array(m); v.set(x); v.fill(x[n - 1], n);
    const dq = new Int32Array(m); let h = 0, tl = 0, nextIn = lo;
    for (let i = 0; i < n; i++) {
      const end = i + hi;
      while (nextIn <= end) {
        const a = v[nextIn];
        if (isMax) { while (tl > h && a >= v[dq[tl - 1]]) tl--; }
        else { while (tl > h && a <= v[dq[tl - 1]]) tl--; }
        dq[tl++] = nextIn++;
      }
      while (dq[h] < i + lo) h++;
      out[i] = v[dq[h]];
    }
    return out;
  }

  // value at t=0 only (outermost temporal operator) -> single pass over the window
  function windowFirst(x, lo, hi, isMax) {
    const n = x.length; let r = isMax ? -Infinity : Infinity;
    for (let i = lo; i <= hi; i++) { const a = i < n ? x[i] : x[n - 1]; if (isMax ? a > r : a < r) r = a; }
    return r;
  }

  function robustness(tree, preds, dt, cache) {
    if (cache && cache.has(tree)) return cache.get(tree);
    const k = tree[0];
    let out;
    if (k === "pred") out = preds[tree[1]];
    else if (k === "and") {
      const parts = tree[1].map(c => robustness(c, preds, dt, cache));
      const n = parts[0].length; out = new Float64Array(n);
      for (let i = 0; i < n; i++) { let m = parts[0][i]; for (let j = 1; j < parts.length; j++) if (parts[j][i] < m) m = parts[j][i]; out[i] = m; }
    } else {
      const lo = Math.ceil(tree[1] / dt - 1e-9), hi = Math.floor(tree[2] / dt + 1e-9);
      out = windowOp(robustness(tree[3], preds, dt, cache), lo, hi, k === "F");
    }
    if (cache) cache.set(tree, out);
    return out;
  }

  // robustness at t=0, reusing shared sub-formulas; outermost window evaluated only at t=0
  function robustness0(tree, preds, dt, cache) {
    const k = tree[0];
    if (k === "pred") return preds[tree[1]][0];
    if (k === "and") { let m = Infinity; for (const c of tree[1]) { const v = robustness0(c, preds, dt, cache); if (v < m) m = v; } return m; }
    const lo = Math.ceil(tree[1] / dt - 1e-9), hi = Math.floor(tree[2] / dt + 1e-9);
    return windowFirst(robustness(tree[3], preds, dt, cache), lo, hi, k === "F");
  }

  function specText(tree, fmt) {
    fmt = fmt || (x => (x / 60).toFixed(1));
    const k = tree[0];
    if (k === "pred") return tree[1];
    if (k === "and") return tree[1].map(c => c[0] === "and" ? "(" + specText(c, fmt) + ")" : specText(c, fmt)).join(" ∧ ");
    const inner = tree[3][0] === "and" ? "(" + specText(tree[3], fmt) + ")" : specText(tree[3], fmt);
    return `${k}[${fmt(tree[1])},${fmt(tree[2])}] ${inner}`;
  }

  function hoeffdingN(eps, delta) { return Math.ceil(Math.log(2 / delta) / (2 * eps * eps)); }

  // small, fast, reproducible uniform generator (mulberry32) — one stream per mission
  function stream(k) {
    let a = k >>> 0;
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function draws(n, C, rnd) {
    const U = C.uncertainty, out = { capacity_factor: [], wind_speed: [], wind_dir: [], power_factor: [] };
    const keys = [["capacity_factor", "capacity_factor"], ["wind_speed", "wind_speed_mps"], ["wind_dir", "wind_dir_rad"], ["power_factor", "power_factor"]];
    for (let i = 0; i < n; i++) for (const [o, u] of keys) out[o].push(U[u][0] + (U[u][1] - U[u][0]) * rnd());
    const ov = C.flight_control_overhead || 0; out.power_factor = out.power_factor.map(v => v + ov);   // flight-control overhead (PX4-calibrated)
    return out;
  }

  // one replication -> robustness of each clause at t=0 (+ optional trace)
  function evalOne(cfg, mission, cat, C, d, i, dt, S, keep) {
    const t_ = timing(mission, C);
    const bp = simulate(cfg, mission, cat, C, d.capacity_factor[i], d.wind_speed[i], d.wind_dir[i], d.power_factor[i]);
    const s = sample(bp, dt, t_.H);
    const pr = predicates(mission, C, s);
    const rob = {}, cache = new Map();
    for (const name in S) rob[name] = robustness0(S[name], pr, dt, cache);
    let minSoc = 1; for (let k = 0; k < s.n; k++) if (s.soc[k] < minSoc) minSoc = s.soc[k];
    return keep ? { rob, minSoc, s, bp } : { rob, minSoc };
  }

  const api = { frameMass, dragAreas, tiltFor, maxAirspeed, leg, configs, massBudget, screen, motorPowerW, timing, spec, specText, simulate, sample,
    predicates, windowOp, robustness, robustness0, hoeffdingN, stream, draws, evalOne, commonFor };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.MissionEngine = api;
})(typeof self !== "undefined" ? self : this);
