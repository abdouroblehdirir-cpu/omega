/* Ω OMEGA 7 — EQ7 reverse-equation lab (1,000,000 equations) */
(function () {
  "use strict";
  const EQ_FAMILY_NAMES = [
    "Inv-Hyperbolic-v7", "Inv-Geometric-v7", "Inv-Arsinh-v7", "Inv-HypGeom-v7", "Inv-LogLinear-v7",
    "Inv-PoisSkew-v7", "Inv-VigRate-v7", "Inv-OddsSpread-v7", "Inv-Harmonic-v7", "Inv-Skellam-v7"
  ];
  const EQ_GRIDS = [
    [0.28007, 1.38007, 1.55007, 4.25007], [0.40011, 1.02011, 1.18011, 1.88011],
    [0.70013, 2.40013, 0.52013, 1.50013], [0.02017, 0.98017, 0.42017, 0.96017],
    [0.14019, 0.58019, 0.28019, 0.74019], [2.20023, 3.80023, 0.34023, 0.98023],
    [2.35029, 3.95029, -4.50029, 6.20029], [2.10031, 3.40031, 0.04031, 0.56031],
    [1.02037, 2.08037, 0.14037, 0.76037], [2.25041, 3.85041, 0.28041, 1.02041]
  ];
  const PER_FAMILY = 100000;
  const TOTAL = 1000000;
  let audit = null;
  let loading = false;
  let scheduled = false;

  const T = {
    en: {
      kicker: "Ω / 1,000,000 EQUATIONS", title: "EQ7 reverse-equation lab",
      intro: "Every EQ7 equation is screened on real settled matches. Live forecasts use a candidate only when it lowers log-loss, lowers RPS and raises average CLV at the same time.",
      homeTitle: "1,000,000 equations. One honest gate.",
      homeBody: "All ten EQ7 families are screened on real results. The lab publishes the family winners and the live lookup.",
      openLab: "Open EQ7 lab", evaluated: "Equations evaluated", families: "Equation families",
      screenMatches: "Screen matches", validationMatches: "Validation matches", testMatches: "Test matches",
      statusPass: "Promoted", statusFail: "Not promoted — lab only",
      bestCandidate: "Best candidate", baseline: "Live model baseline", candidate: "Candidate",
      logloss: "Log-loss", rps: "RPS", clv: "Average CLV", blend: "Blend", family: "Family",
      formula: "Formula", lookupTitle: "Look up any EQ7 ID", lookupHint: "Enter an ID from EQ7-0000001 to EQ7-1000000. The formula reads the model's own 1X2 probabilities as fair odds; no bookmaker price is an input.",
      lookupBtn: "Inspect", lookupLabel: "Equation ID", example: "Example fixture", model: "Model 1X2", output: "Equation 1X2",
      noFixture: "No rated fixture is loaded right now. The ID, family, parameters and formula are shown.", invalid: "Use an equation ID from EQ7-0000001 to EQ7-1000000.",
      note: "Ten families reuse one goals grid and one result mapping. They are parameter grid points, not a million independent trained models. This is an audit and research lab, not betting advice."
    },
    fr: {
      kicker: "Ω / 1 000 000 D'ÉQUATIONS", title: "Laboratoire d'équations inverses EQ7",
      intro: "Chaque équation EQ7 est criblée sur de vrais matchs terminés. Les prévisions en direct n'utilisent un candidat que s'il réduit la perte log, réduit le RPS et augmente la CLV moyenne en même temps.",
      homeTitle: "1 000 000 d'équations. Une porte honnête.",
      homeBody: "Les dix familles EQ7 sont criblées sur de vrais résultats. Le laboratoire publie les gagnantes par famille et la recherche en direct.",
      openLab: "Ouvrir le laboratoire EQ7", evaluated: "Équations évaluées", families: "Familles d'équations",
      screenMatches: "Matchs de criblage", validationMatches: "Matchs de validation", testMatches: "Matchs de test",
      statusPass: "Promu", statusFail: "Non promu — laboratoire seulement",
      bestCandidate: "Meilleur candidat", baseline: "Modèle en direct de référence", candidate: "Candidat",
      logloss: "Perte log", rps: "RPS", clv: "CLV moyenne", blend: "Mélange", family: "Famille",
      formula: "Formule", lookupTitle: "Rechercher un identifiant EQ7", lookupHint: "Entrez un identifiant de EQ7-0000001 à EQ7-1000000. La formule lit les probabilités 1X2 du modèle comme cotes équitables ; aucune cote de bookmaker n'entre en entrée.",
      lookupBtn: "Inspecter", lookupLabel: "Identifiant d'équation", example: "Match d'exemple", model: "Modèle 1X2", output: "Équation 1X2",
      noFixture: "Aucun match noté n'est chargé pour le moment. L'identifiant, la famille, les paramètres et la formule sont affichés.", invalid: "Utilisez un identifiant de EQ7-0000001 à EQ7-1000000.",
      note: "Dix familles partagent une grille de buts et une projection de résultat. Ce sont des points de grille de paramètres, pas un million de modèles indépendants. C'est un laboratoire d'audit et de recherche, pas un conseil de pari."
    }
  };
  function lang() { return window.OMEGA_I18N && window.OMEGA_I18N.getLang() === "fr" ? "fr" : "en"; }
  function tt() { return T[lang()]; }
  function esc(s) {
    if (window.OMEGA && window.OMEGA.esc) return window.OMEGA.esc(String(s == null ? "" : s));
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function pct(x) { return (Number(x) * 100).toFixed(1); }
  function num(x, d) { const n = Number(x); return Number.isFinite(n) ? n.toFixed(d == null ? 3 : d) : "—"; }

  function eqFormula(fam, a, b) {
    const A = Number(a).toFixed(5), B = Number(b).toFixed(5);
    if (fam === 0) return `l_HA = 0.5 * (mu_h +/- ${B} * tanh(${A} * ln(pH/pA)))`;
    if (fam === 1) return `lH = ${B}*(OA/OH)^${A}; lA = ${(Number(b) - 0.06).toFixed(5)}*(OH/OA)^${A}`;
    if (fam === 2) return `lH = 1.46*arsinh(${A}*pH/pA)^${(0.65 * Number(b)).toFixed(5)}; lA = 1.39*arsinh(${A}*pA/pH)^${(0.65 * Number(b)).toFixed(5)}`;
    if (fam === 3) return `l_HA = ${A}*l_geom(${B}) + ${(1 - Number(a)).toFixed(5)}*l_hyp(0.80, 2.45)`;
    if (fam === 4) return `lH = exp(${A} + ${B}*ln(OA/OH)); lA = exp(${(Number(a) - 0.04).toFixed(5)} - ${B}*ln(OA/OH))`;
    if (fam === 5) return `mu = ${A}*(0.26/pD)^0.35; dm = ${B}*ln(pH/pA)`;
    if (fam === 6) return `mu = ${A} + ${B}*(V - 0.08); dm = 0.62*ln(pH/pA)`;
    if (fam === 7) return `mu = ${A} + ${B}*|ln(OA/OH)|; dm = 0.66*ln(pH/pA)`;
    if (fam === 8) return `lH = ${A}*OA/(OH + ${B}*OD); lA = ${(Number(a) - 0.06).toFixed(5)}*OH/(OA + ${B}*OD)`;
    return `mu = ${A}*(1 - 0.5*(pD-0.24)); dm = ${B}*sqrt(mu)*1.45*(pH-pA)`;
  }
  function eqInfo(id) {
    const text = String(id || "").trim().toUpperCase().replace(/^EQ7-/, "");
    if (!/^\d+$/.test(text)) throw new Error(tt().invalid);
    const n = Number(text);
    if (!Number.isFinite(n) || n < 1 || n > TOTAL) throw new Error(tt().invalid);
    const zero = n - 1, fam = Math.floor(zero / PER_FAMILY), rem = zero % PER_FAMILY;
    const i1 = Math.floor(rem / 200), i2 = rem % 200, g = EQ_GRIDS[fam];
    const a = g[0] + (g[1] - g[0]) * i1 / 499, b = g[2] + (g[3] - g[2]) * i2 / 199;
    return { id: "EQ7-" + String(n).padStart(7, "0"), number: n, familyIndex: fam, family: EQ_FAMILY_NAMES[fam], a, b, formula: eqFormula(fam, a, b) };
  }
  function eqLambdas(fam, a, b, probs) {
    let ph = Math.max(1e-6, Number(probs[0]) || 0), pd = Math.max(1e-6, Number(probs[1]) || 0), pa = Math.max(1e-6, Number(probs[2]) || 0);
    const s = ph + pd + pa; ph /= s; pd /= s; pa /= s;
    const oh = 1 / ph, od = 1 / pd, oa = 1 / pa;
    const logRatio = Math.log(Math.max(ph, 1e-6) / Math.max(pa, 1e-6));
    const oaOh = Math.max(0.03, Math.min(35, oa / Math.max(oh, 0.1)));
    const ohOa = Math.max(0.03, Math.min(35, oh / Math.max(oa, 0.1)));
    const muHyp = Math.max(1.4, Math.min(4.9, 2.85 + 0.9 * (0.28 - pd) * 4.0));
    if (fam === 0) { const dm = b * Math.tanh(a * logRatio); return [0.5 * (muHyp + dm), 0.5 * (muHyp - dm)]; }
    if (fam === 1) return [b * Math.pow(oaOh, a), (b - 0.06) * Math.pow(ohOa, a)];
    if (fam === 2) return [1.46 * Math.pow(Math.asinh(a * Math.max(ph, 1e-4) / Math.max(pa, 0.03)), 0.65 * b),
      1.39 * Math.pow(Math.asinh(a * Math.max(pa, 1e-4) / Math.max(ph, 0.03)), 0.65 * b)];
    if (fam === 3) {
      const lhg = 1.48 * Math.pow(oaOh, b), lag = 1.42 * Math.pow(ohOa, b);
      const dmh = 2.45 * Math.tanh(0.80 * logRatio);
      return [a * lhg + (1 - a) * 0.5 * (muHyp + dmh), a * lag + (1 - a) * 0.5 * (muHyp - dmh)];
    }
    if (fam === 4) return [Math.exp(a + b * Math.log(oaOh)), Math.exp(a - 0.04 - b * Math.log(oaOh))];
    if (fam === 5) { const mu = Math.max(1.4, Math.min(4.9, a * Math.pow(0.26 / Math.max(pd, 0.06), 0.35))), dm = b * logRatio; return [0.5 * (mu + dm), 0.5 * (mu - dm)]; }
    if (fam === 6) { const mu = Math.max(1.4, Math.min(5.0, a + b * (0 - 0.08))), dm = 0.62 * logRatio; return [0.5 * (mu + dm), 0.5 * (mu - dm)]; }
    if (fam === 7) { const mu = Math.max(1.4, Math.min(5.0, a + b * Math.abs(Math.log(oaOh)))), dm = 0.66 * logRatio; return [0.5 * (mu + dm), 0.5 * (mu - dm)]; }
    if (fam === 8) return [a * oa / (oh + b * od), (a - 0.06) * oh / (oa + b * od)];
    const mu = Math.max(1.4, Math.min(4.9, a * (1 - 0.5 * (pd - 0.24)))), dm = b * Math.sqrt(mu) * 1.45 * (ph - pa);
    return [0.5 * (mu + dm), 0.5 * (mu - dm)];
  }
  function eqPoisson(lam) { const out = [Math.exp(-lam)]; let p = out[0]; for (let k = 1; k < 8; k++) { p *= lam / k; out.push(p); } return out; }
  function eqResult(lh, la) {
    lh = Math.max(0.08, Math.min(4.60, lh)); la = Math.max(0.08, Math.min(4.60, la));
    const ph = eqPoisson(lh), pa = eqPoisson(la); let home = 0, draw = 0;
    for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) { const z = ph[i] * pa[j]; if (i > j) home += z; else if (i === j) draw += z; }
    const total = ph.reduce((s, x) => s + x, 0) * pa.reduce((s, x) => s + x, 0) || 1;
    home /= total; draw /= total; const away = Math.max(0, 1 - home - draw), s = home + draw + away || 1;
    return [home / s, draw / s, away / s];
  }
  function eqPredict(info, probs) { const l = eqLambdas(info.familyIndex, info.a, info.b, probs); return eqResult(l[0], l[1]); }

  function exampleFixture() {
    const st = window.OMEGA && window.OMEGA.state;
    const fixtures = (st && st.data && st.data.predictions && st.data.predictions.fixtures) || [];
    const f = fixtures.find((x) => x && x.rated && x.probs && Array.isArray(x.probs["1x2"]));
    if (!f) return null;
    return { match: f, probs: f.probs["1x2"].map(Number) };
  }

  function labHtml() {
    const x = audit, t = tt(), reg = x.registry || {};
    const rows = (x.familyWinners || []).map((w, i) => {
      const v = w.validation || {}, te = w.test || {};
      return '<tr><td class="num">' + (i + 1) + '</td><td><b>' + esc(w.family) + '</b><br><code class="eq7-id">' + esc(w.id) + '</code></td>' +
        '<td><code class="eq7-formula">' + esc(w.formula) + '</code></td><td class="num">' + esc(w.blendWeight) + '</td>' +
        '<td class="num">' + num(v.logLoss, 4) + '</td><td class="num">' + num(te.logLoss, 4) + '</td>' +
        '<td class="num">' + num(te.rps, 4) + '</td><td class="num">' + (te.clv == null ? '—' : num(te.clv, 4)) + '</td></tr>';
    }).join('');
    const sel = x.selected || {}, bt = (x.baseline || {}).test || {}, st = sel.test || {};
    const promoted = !!x.promoted;
    const cards = [
      [t.evaluated, Number(x.evaluated || 0).toLocaleString(), "lime"],
      [t.families, reg.families || 10, "cyan"],
      [t.screenMatches, x.screenMatches || 0, "violet"],
      [t.validationMatches, x.validationMatches || 0, "orange"],
      [t.testMatches, x.testMatches || 0, "magenta"]
    ].map((c) => '<div class="eq7-stat" style="--ec:var(--' + c[2] + ')"><span>' + esc(c[0]) + '</span><b>' + esc(c[1]) + '</b></div>').join('');
    const gate = promoted
      ? '<span class="eq7-badge ok">' + esc(t.statusPass) + '</span>'
      : '<span class="eq7-badge no">' + esc(t.statusFail) + '</span>';
    const compare = '<div class="eq7-compare">' +
      '<div><span>' + esc(t.baseline) + '</span><b>' + esc(t.logloss) + ' ' + num(bt.logLoss, 4) + ' · ' + esc(t.rps) + ' ' + num(bt.rps, 4) + ' · ' + esc(t.clv) + ' ' + (bt.clv == null ? '—' : num(bt.clv, 4)) + '</b></div>' +
      '<div><span>' + esc(t.candidate) + (sel.id ? ' · ' + esc(sel.id) + ' · ' + esc(sel.family) : '') + '</span><b>' + esc(t.logloss) + ' ' + num(st.logLoss, 4) + ' · ' + esc(t.rps) + ' ' + num(st.rps, 4) + ' · ' + esc(t.clv) + ' ' + (st.clv == null ? '—' : num(st.clv, 4)) + '</b></div></div>';
    return '<section class="section eq7-lab" id="eq7-lab">' +
      '<div class="section-head"><div><span class="kicker">' + esc(t.kicker) + '</span><h2 class="pixel">' + esc(t.title) + '</h2></div>' + gate + '</div>' +
      '<p class="eq7-intro">' + esc(t.intro) + '</p>' +
      '<div class="eq7-stats">' + cards + '</div>' +
      '<div class="eq7-grid">' +
        '<div class="panel eq7-panel"><h3>' + esc(t.formula) + '</h3><div class="tbl-wrap"><table class="tbl eq7-table"><thead><tr><th>#</th><th>' + esc(t.family) + '</th><th>' + esc(t.formula) + '</th><th class="num">' + esc(t.blend) + '</th><th class="num">' + esc(t.logloss) + '</th><th class="num">' + esc(t.logloss) + ' test</th><th class="num">' + esc(t.rps) + '</th><th class="num">' + esc(t.clv) + '</th></tr></thead><tbody>' + rows + '</tbody></table></div>' + compare + '</div>' +
        '<div class="panel eq7-panel eq7-lookup"><h3>' + esc(t.lookupTitle) + '</h3><p>' + esc(t.lookupHint) + '</p>' +
          '<div class="eq7-form"><input id="eq7-input" type="text" inputmode="numeric" autocomplete="off" spellcheck="false" value="EQ7-0100001" aria-label="' + esc(t.lookupLabel) + '"><button type="button" class="btn" id="eq7-run">' + esc(t.lookupBtn) + ' <span aria-hidden="true">→</span></button></div>' +
          '<div id="eq7-result" class="eq7-result" aria-live="polite"></div>' +
        '</div>' +
      '</div><p class="tbl-note">' + esc(t.note) + '</p></section>';
  }
  function homeHtml() {
    const t = tt(), x = audit || {}, sel = x.selected || {};
    return '<section class="section eq7-home" id="eq7-teaser">' +
      '<div class="eq7-home-inner"><div><span class="kicker">' + esc(t.kicker) + '</span><h2 class="pixel">' + esc(t.homeTitle) + '</h2><p>' + esc(t.homeBody) + '</p></div>' +
      '<div class="eq7-home-side"><div class="eq7-stat" style="--ec:var(--lime)"><span>' + esc(t.evaluated) + '</span><b>' + Number(x.evaluated || 0).toLocaleString() + '</b></div>' +
      '<div class="eq7-stat" style="--ec:var(--cyan)"><span>' + esc(t.bestCandidate) + '</span><b>' + esc(sel.id || '—') + '</b></div>' +
      '<a class="btn" href="performance.html#eq7-lab">' + esc(t.openLab) + ' <span aria-hidden="true">→</span></a></div></div></section>';
  }
  function predHtml() {
    const t = tt(), x = audit || {};
    return '<section class="section eq7-strip" id="eq7-strip"><div class="eq7-home-inner"><div><span class="kicker">' + esc(t.kicker) + '</span><b>' + Number(x.evaluated || 0).toLocaleString() + ' ' + esc(t.evaluated.toLowerCase()) + '</b></div><a class="btn" href="performance.html#eq7-lab">' + esc(t.openLab) + ' <span aria-hidden="true">→</span></a></div></section>';
  }
  function runLookup() {
    const box = document.getElementById("eq7-result"); if (!box) return;
    const input = document.getElementById("eq7-input"); const t = tt();
    try {
      const info = eqInfo(input ? input.value : "EQ7-0100001");
      const ex = exampleFixture();
      let body = '<div class="eq7-res-head"><span class="eq7-id-pill">' + esc(info.id) + '</span><b>' + esc(info.family) + '</b></div>' +
        '<code class="eq7-formula">' + esc(info.formula) + '</code>' +
        '<div class="eq7-params"><span>a = <b>' + info.a.toFixed(5) + '</b></span><span>b = <b>' + info.b.toFixed(5) + '</b></span></div>';
      if (!ex) { body += '<p class="tbl-note">' + esc(t.noFixture) + '</p>'; box.innerHTML = body; return; }
      const out = eqPredict(info, ex.probs), m = ex.match;
      const league = (lang() === "fr" ? m.league_fr : m.league_en) || m.comp || "";
      body += '<div class="eq7-example"><small>' + esc(t.example) + '</small><b>' + esc(m.home) + ' — ' + esc(m.away) + '</b><span>' + esc(league) + '</span></div>' +
        '<div class="eq7-out-grid"><div><small>' + esc(t.model) + '</small><span>1 ' + pct(ex.probs[0]) + '% · X ' + pct(ex.probs[1]) + '% · 2 ' + pct(ex.probs[2]) + '%</span></div>' +
        '<div><small>' + esc(t.output) + '</small><span>1 ' + pct(out[0]) + '% · X ' + pct(out[1]) + '% · 2 ' + pct(out[2]) + '%</span></div></div>' +
        '<div class="eq7-bars"><span style="width:' + (out[0] * 100).toFixed(1) + '%;background:var(--lime)"></span><span style="width:' + (out[1] * 100).toFixed(1) + '%;background:var(--orange)"></span><span style="width:' + (out[2] * 100).toFixed(1) + '%;background:var(--cyan)"></span></div>';
      box.innerHTML = body;
    } catch (err) {
      box.innerHTML = '<div class="eq7-notice">' + esc(err.message || t.invalid) + '</div>';
    }
  }
  function bind() {
    const main = document.getElementById("main"); if (!main) return;
    main.addEventListener("click", (e) => { if (e.target.closest("#eq7-run")) runLookup(); });
    main.addEventListener("keydown", (e) => { if (e.target && e.target.id === "eq7-input" && e.key === "Enter") { e.preventDefault(); runLookup(); } });
  }
  function mount() {
    scheduled = false;
    const main = document.getElementById("main"); if (!main || !audit) return;
    const page = document.body.getAttribute("data-page");
    if (page === "performance") {
      if (!document.getElementById("eq7-lab")) { main.insertAdjacentHTML("beforeend", labHtml()); runLookup(); }
    } else if (page === "home") {
      if (!document.getElementById("eq7-teaser")) main.insertAdjacentHTML("beforeend", homeHtml());
    } else if (page === "prediction") {
      if (!document.getElementById("eq7-strip")) main.insertAdjacentHTML("beforeend", predHtml());
    }
  }
  function schedule() {
    if (scheduled) return; scheduled = true;
    requestAnimationFrame(() => setTimeout(mount, 0));
  }
  async function load() {
    if (loading) return;
    loading = true;
    try {
      const r = await fetch("data/equations.json?t=" + Date.now(), { cache: "no-store" });
      if (!r.ok) throw new Error("equations " + r.status);
      audit = await r.json();
      schedule();
    } catch (e) { /* lab is additive; the rest of the site continues */ }
    loading = false;
  }
  function boot() {
    const main = document.getElementById("main");
    if (main) {
      bind();
      new MutationObserver(schedule).observe(main, { childList: true });
    }
    load();
  }
  window.OMEGA_EQ = { eqInfo: eqInfo, eqPredict: eqPredict, runLookup: runLookup, mount: mount };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
