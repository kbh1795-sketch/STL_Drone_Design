const fs = require("fs"), path = require("path");
const ME = require(path.join(__dirname, "..", "engine", "engine.js"));
const J = JSON.parse(fs.readFileSync(process.argv[2]));
const cat = J.catalog, C = J.missions.common;
let maxd = 0, signFlip = 0, n = 0, scrMismatch = 0;
for (const [mk, sc] of Object.entries(J.screens)) {
  const m = J.missions.missions[mk];
  for (const cfg of ME.configs(cat)) if (ME.screen(cfg, m, cat, C).ok !== sc[cfg.id]) scrMismatch++;
}
for (const cs of J.cases) {
  const m = J.missions.missions[cs.mission], S = ME.spec(m, C);
  for (let i = 0; i < cs.draws.wind_speed.length; i++) {
    const r = ME.evalOne(cs.cfg, m, cat, C, cs.draws, i, J.dt, S, false);
    for (const k in S) {
      const a = r.rob[k], b = cs.rob[k][i]; n++;
      maxd = Math.max(maxd, Math.abs(a - b));
      if ((a > 0) !== (b > 0)) signFlip++;
    }
    maxd = Math.max(maxd, Math.abs(r.minSoc - cs.minsoc[i]));
  }
}
console.log(`compared ${n} clause values; max |JS-Py| = ${maxd.toExponential(2)}; verdict flips = ${signFlip}; screen mismatches = ${scrMismatch}`);
process.exit(maxd < 1e-9 && signFlip === 0 && scrMismatch === 0 ? 0 : 1);
