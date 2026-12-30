/* OMEGA browser-data-loader regression tests (Node.js built-in test runner). */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const CORE_PATH = path.join(__dirname, "..", "assets", "js", "core.js");
const KEYS = ["meta", "predictions", "performance", "news", "ledger", "health"];

function snapshot(stamp = "2026-12-26T12:00:00Z") {
  return {
    meta: { generated_at: stamp, generated_at_eat: "26 Dec 2026 · 15:00 EAT", refresh_minutes: 30 },
    predictions: { generated_at: stamp, fixtures: [] },
    performance: { generated_at: stamp },
    news: { generated_at: stamp, items: [] },
    ledger: { generated_at: stamp, records: [] },
    health: { status: "ok", last_run_utc: stamp },
  };
}

function harness({ responses, cache } = {}) {
  const storage = new Map();
  if (cache) storage.set("omega_cache_v1", JSON.stringify({ at: 1, data: cache }));
  const document = {
    body: { dataset: { page: "home" } },
    documentElement: { lang: "en" },
    querySelector: () => null,
    querySelectorAll: () => [],
  };
  const window = { OMEGA_I18N: {
    t: (key) => key,
    getLang: () => "en",
    pickLabel: () => "",
    D: {},
  }};
  const fetch = async (url) => {
    const key = KEYS.find((item) => url.startsWith("data/" + item + ".json"));
    if (!key) throw new Error("unexpected URL " + url);
    const value = responses && Object.prototype.hasOwnProperty.call(responses, key)
      ? responses[key] : snapshot()[key];
    if (value instanceof Error) throw value;
    if (value && value.__httpError) return { ok: false, status: value.__httpError };
    return { ok: true, json: async () => value };
  };
  vm.runInNewContext(fs.readFileSync(CORE_PATH, "utf8"), {
    window,
    document,
    localStorage: {
      getItem: (key) => storage.has(key) ? storage.get(key) : null,
      setItem: (key, value) => storage.set(key, value),
    },
    fetch,
    Date,
    Intl,
    Math,
    JSON,
    Array,
    String,
    Number,
    Object,
    Promise,
    setTimeout,
    clearTimeout,
    setInterval: () => 0,
    requestAnimationFrame: () => 0,
    MutationObserver: class { observe() {} },
  }, { filename: CORE_PATH });
  return { omega: window.OMEGA, storage };
}

test("keeps data quality visible independently from snapshot age", () => {
  const { omega } = harness();
  omega.state.data.meta = {
    generated_at: new Date().toISOString(),
    pipeline_status: "degraded",
    pipeline_issues: ["historical_rows_quarantined"],
  };
  assert.deepEqual(JSON.parse(JSON.stringify(omega.qualityStatus())), {
    cls: "warn", key: "data_degraded",
    issues: ["historical_rows_quarantined"],
  });
  assert.equal(omega.freshness().key, "data_fresh");
  omega.state.data.meta.generated_at = new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString();
  assert.equal(omega.qualityStatus().key, "data_degraded");
  assert.equal(omega.freshness().key, "data_stale");
});

test("accepts a complete coherent download and updates the local cache", async () => {
  const { omega, storage } = harness();
  await omega.loadData(false);
  assert.equal(omega.state.offline, false);
  assert.equal(omega.state.partial, false);
  assert.equal(omega.state.data.health.status, "ok");
  assert.ok(storage.has("omega_cache_v1"));
  assert.equal(JSON.parse(storage.get("omega_cache_v1")).data.meta.generated_at,
    "2026-12-26T12:00:00Z");
});

test("rejects a mixed-generation download and falls back to coherent cache", async () => {
  const cached = snapshot("2026-12-26T11:00:00Z");
  const incoming = snapshot("2026-12-26T12:00:00Z");
  incoming.news.generated_at = "2026-12-26T11:59:00Z";
  const { omega } = harness({ cache: cached, responses: incoming });
  await omega.loadData(false);
  assert.equal(omega.state.data.meta.generated_at, cached.meta.generated_at);
  assert.equal(omega.state.offline, true);
  assert.equal(omega.state.partial, true);
  assert.match(omega.state.dataErrors[0], /snapshot/);
});

test("rejects a snapshot more than five minutes in the future", async () => {
  const cached = snapshot("2026-12-26T11:00:00Z");
  const future = new Date(Date.now() + 10 * 60 * 1000).toISOString().replace(".000Z", "Z");
  const { omega } = harness({ cache: cached, responses: snapshot(future) });
  await omega.loadData(false);
  assert.equal(omega.state.data.meta.generated_at, cached.meta.generated_at);
  assert.equal(omega.state.offline, true);
  assert.equal(omega.state.partial, true);
});

test("uses a coherent cache when all six requests fail", async () => {
  const responses = Object.fromEntries(KEYS.map((key) => [key, new Error("network unavailable")]));
  const cached = snapshot("2026-12-26T11:00:00Z");
  const { omega } = harness({ cache: cached, responses });
  await omega.loadData(false);
  assert.equal(omega.state.data.meta.generated_at, cached.meta.generated_at);
  assert.equal(omega.state.offline, true);
  assert.equal(omega.state.partial, true);
  assert.equal(omega.state.dataErrors.length, KEYS.length);
});

test("does not invent a usable snapshot when requests fail and cache is invalid", async () => {
  const responses = Object.fromEntries(KEYS.map((key) => [key, new Error("network unavailable")]));
  const { omega } = harness({ responses, cache: { meta: { generated_at: "invalid" } } });
  await omega.loadData(false);
  assert.equal(omega.state.data.meta, null);
  assert.equal(omega.state.offline, true);
  assert.equal(omega.state.partial, false);
});

const PERFORMANCE_PATH = path.join(__dirname, "..", "assets", "js", "performance.js");

function performanceValidators() {
  const source = fs.readFileSync(PERFORMANCE_PATH, "utf8");
  const start = source.indexOf("function validPickSummary");
  const end = source.indexOf("const liveEntries", start);
  assert.ok(start >= 0 && end > start, "performance ledger validators must be present");
  const validatorSource = source.slice(start, end);
  return vm.runInNewContext(
    validatorSource + "\n({ validPickSummary, validLiveEntry, validSettledEntry })",
    { Number, Array, Object, Math }
  );
}

function validLivePick(overrides = {}) {
  return {
    selection_eligible: true,
    status: "pending",
    home: "Home FC",
    away: "Away FC",
    top_pick: { pick: "1", p: 0.62 },
    safest: { pick: "1X", p: 0.81 },
    ...overrides,
  };
}

test("performance ledger validators accept valid live entries and reject malformed pick summaries", () => {
  const { validPickSummary, validLiveEntry } = performanceValidators();
  assert.equal(validLiveEntry(validLivePick()), true);
  assert.equal(validPickSummary({ pick: "1", p: 0.62 }), true);
  for (const bad of [null, {}, { pick: "", p: 0.5 }, { pick: "1", p: NaN },
    { pick: "1", p: 1.01 }, { pick: "1", p: "0.8" }]) {
    assert.equal(validPickSummary(bad), false);
  }
});

test("performance ledger filters malformed live rows before rendering nested picks", () => {
  const { validLiveEntry, validSettledEntry } = performanceValidators();
  const malformed = [
    null,
    validLivePick({ top_pick: null }),
    validLivePick({ safest: { pick: "1X", p: Infinity } }),
    validLivePick({ home: "" }),
    validLivePick({ selection_eligible: false }),
  ];
  const valid = validLivePick();
  const visible = [...malformed, valid].filter(
    (entry) => validLiveEntry(entry) &&
      (entry.status !== "settled" || validSettledEntry(entry))
  );
  assert.deepEqual(visible, [valid]);
});

test("performance ledger rejects settled rows without verified settlement metrics", () => {
  const { validSettledEntry } = performanceValidators();
  const settled = validLivePick({
    status: "settled",
    settlement_verification: "independently_verified",
    date_eat: "2026-12-26",
    score: [2, 1],
    p1x2: [0.62, 0.21, 0.17],
    brier: 0.4,
    logloss: 0.7,
    top_hit: true,
    safest_hit: true,
  });
  assert.equal(validSettledEntry(settled), true);
  assert.equal(validSettledEntry({ ...settled, settlement_verification: "unverified" }), false);
  assert.equal(validSettledEntry({ ...settled, brier: NaN }), false);
  assert.equal(validSettledEntry({ ...settled, score: [2, 1.5] }), false);
});

const PREDICTION_PATH = path.join(__dirname, "..", "assets", "js", "prediction.js");

function predictionRenderableValidator() {
  const source = fs.readFileSync(PREDICTION_PATH, "utf8");
  const start = source.indexOf("function isRenderableRatedFixture");
  const close = source.indexOf("\n  }\n", start);
  const end = close < 0 ? -1 : close + 5;
  assert.ok(start >= 0 && end > start, "prediction renderability guard must be present");
  return vm.runInNewContext(
    source.slice(start, end) + "\n isRenderableRatedFixture",
    { Number, Array }
  );
}

function ratedPredictionFixture() {
  return {
    rated: true,
    probs: {
      "1x2": [0.45, 0.25, 0.30],
      dc: { "1X": 0.70, "X2": 0.55, "12": 0.75 },
      dnb: [0.60, 0.40],
      ou: { "1.5": [0.75, 0.25], "2.5": [0.55, 0.45], "3.5": [0.35, 0.65] },
      btts: [0.52, 0.48],
    },
    xg: { home: 1.4, away: 1.1, total: 2.5 },
    ratings: { elo_diff: 35 },
    top_scores: [["1-1", 0.12], ["1-0", 0.10]],
    top_pick: { pick: "1", p: 0.45 },
    safest: { pick: "1X", p: 0.70 },
    picks: {
      ou15: ["O1.5", 0.75], ou25: ["O2.5", 0.55], ou35: ["U3.5", 0.65],
      btts: ["BTTS", 0.52], cs: ["1-1", 0.12], "1x2": ["1", 0.45],
      dc: ["1X", 0.70], dnb: ["H", 0.60],
    },
  };
}

test("prediction renderer accepts complete rated payloads and fails closed on malformed nested data", () => {
  const valid = predictionRenderableValidator();
  const fixture = ratedPredictionFixture();
  assert.equal(valid(fixture), true);
  for (const malformed of [
    { ...fixture, probs: null },
    { ...fixture, xg: { home: 1, away: 1 } },
    { ...fixture, ratings: null },
    { ...fixture, top_scores: null },
    { ...fixture, safest: null },
    { ...fixture, picks: { ...fixture.picks, ou25: null } },
    { ...fixture, rated: false },
  ]) {
    assert.equal(valid(malformed), false);
  }
});


const PREDICTIONS_PATH = path.join(__dirname, "..", "data", "predictions.json");

test("current prediction snapshot satisfies the renderer's rated-fixture contract", () => {
  const payload = JSON.parse(fs.readFileSync(PREDICTIONS_PATH, "utf8"));
  assert.ok(Array.isArray(payload.fixtures), "prediction snapshot must contain fixtures");
  const renderable = predictionRenderableValidator();
  const rated = payload.fixtures.filter((fixture) => fixture && fixture.rated === true);
  assert.ok(rated.length > 0, "snapshot must contain at least one rated fixture");
  const rejected = rated.filter((fixture) => !renderable(fixture));
  assert.deepEqual(rejected.map((fixture) => fixture.id), []);
});

test("current prediction snapshot has unique public fixture IDs", () => {
  const payload = JSON.parse(fs.readFileSync(PREDICTIONS_PATH, "utf8"));
  const ids = payload.fixtures.map((fixture) => fixture && fixture.id);
  assert.ok(ids.every((id) => typeof id === "string" && id.length > 0),
    "every fixture must have a non-empty public ID");
  assert.equal(new Set(ids).size, ids.length,
    "fixture IDs must be unique for DOM cards, drawers, and deep links");
});

test("rated snapshot probabilities and selected picks reconcile across markets", () => {
  const payload = JSON.parse(fs.readFileSync(PREDICTIONS_PATH, "utf8"));
  const rated = payload.fixtures.filter((fixture) => fixture && fixture.rated === true);
  const near = (a, b) => Number.isFinite(a) && Number.isFinite(b) && Math.abs(a - b) <= 0.0011;
  for (const fixture of rated) {
    const p = fixture.probs;
    const k = fixture.picks;
    assert.ok(near(p["1x2"].reduce((sum, value) => sum + value, 0), 1), fixture.id + ": 1X2 sum");
    assert.ok(near(p.dc["1X"], p["1x2"][0] + p["1x2"][1]), fixture.id + ": 1X");
    assert.ok(near(p.dc.X2, p["1x2"][1] + p["1x2"][2]), fixture.id + ": X2");
    assert.ok(near(p.dc["12"], p["1x2"][0] + p["1x2"][2]), fixture.id + ": 12");
    for (const line of ["1.5", "2.5", "3.5"]) {
      assert.ok(near(p.ou[line][0] + p.ou[line][1], 1), fixture.id + ": O/U " + line);
    }
    assert.ok(near(p.btts[0] + p.btts[1], 1), fixture.id + ": BTTS");
    assert.ok(near(p.dnb[0] + p.dnb[1], 1), fixture.id + ": DNB");
    assert.equal(fixture.top_pick.pick, k["1x2"][0], fixture.id + ": top pick label");
    assert.ok(near(fixture.top_pick.p, k["1x2"][1]), fixture.id + ": top pick probability");
    const safest = k[fixture.safest.market];
    assert.ok(Array.isArray(safest), fixture.id + ": safest market exists");
    assert.equal(fixture.safest.pick, safest[0], fixture.id + ": safest pick label");
    assert.ok(near(fixture.safest.p, safest[1]), fixture.id + ": safest probability");
  }
});

const PERFORMANCE_RENDERER_PATH = path.join(__dirname, "..", "assets", "js", "performance.js");

test("performance renderer fails closed on legacy live and value metrics", () => {
  const source = fs.readFileSync(PERFORMANCE_RENDERER_PATH, "utf8");
  assert.match(source, /const liveMetricsValid = lr\.metrics_validated === true;/);
  assert.match(source, /const valueVerified = v\.status === "verified";/);
  assert.match(source, /const valueBody = valueVerified/);
  assert.doesNotMatch(source, /clvKv|lr\.clv_n|lr\.clv_avg/);

  const legacySnapshot = { live_record: { settled: 21, pending: 247 }, value: { roi: -0.0853 } };
  assert.notEqual(legacySnapshot.live_record.metrics_validated, true);
  assert.notEqual(legacySnapshot.value.status, "verified");

  const validatedSnapshot = {
    live_record: { metrics_validated: true },
    value: { status: "verified" },
  };
  assert.equal(validatedSnapshot.live_record.metrics_validated === true, true);
  assert.equal(validatedSnapshot.value.status === "verified", true);
});



test("homepage suppresses unvalidated live metrics and malformed rated fixtures", () => {
  const home = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "home.js"), "utf8");
  assert.match(home, /const liveMetricsValid = lr\.metrics_validated === true;/);
  assert.match(home, /liveMetricsValid \? \(lr\.pending \|\| 0\) : "—"/);
  assert.match(home, /liveMetricsValid && settled > 0/);
  assert.match(home, /function renderableRatedFixture\(f\)/);
  assert.match(home, /f\.rated !== true/);
  assert.match(home, /renderableRatedFixture\(f\)/);
  assert.match(home, /f\.verified === true && renderableRatedFixture\(f\)/);
});


test("fixture summary counts only fully renderable rated predictions", () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "prediction.js"), "utf8");
  assert.match(source, /const rated = list\.filter\(isRenderableRatedFixture\);/);
});


test("homepage rated-fixture gate matches the complete prediction payload contract", () => {
  const home = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "home.js"), "utf8");
  assert.match(home, /p\["1x2"\]\.every\(probability\)/);
  assert.match(home, /\["1X", "X2", "12"\]\.every\(\(x\) => probability\(p\.dc\[x\]\)\)/);
  assert.match(home, /f\.top_scores\.every\(pair\)/);
  assert.match(home, /\["ou15", "ou25", "ou35", "btts", "cs", "1x2", "dc", "dnb"\]\.every\(\(x\) => pair\(k\[x\]\)\)/);
  assert.match(home, /f\.selection_eligible !== true/);
});


test("prediction value board hides historical ROI unless explicitly verified", () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "prediction.js"), "utf8");
  assert.match(source, /perfV\.status !== "verified" \|\| perfV\.roi == null/);
});


test("prediction odds badge and drawer disclose unverified quote timing", () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "prediction.js"), "utf8");
  assert.match(source, /f\.odds_provenance && f\.odds_provenance\.eligible === true\) badges\.push/);
  assert.match(source, /b_odds_unverified/);
  assert.match(source, /const timingNote = f\.odds_provenance/);
  assert.match(source, /t\("odds_timing_unverified"\)/);
  const translations = fs.readFileSync(path.join(__dirname, "..", "assets", "js", "i18n.js"), "utf8");
  assert.match(translations, /b_odds: \["Odds retrieved before kick-off", "Cotes récupérées avant le coup d’envoi"\]/);
  assert.match(translations, /b_odds_unverified: \["Odds timing unverified", "Horaire des cotes non vérifié"\]/);
});


const PROVENANCE_RENDERER_PATH = path.join(__dirname, "..", "assets", "js", "performance.js");

function provenanceRenderer() {
  const source = fs.readFileSync(PROVENANCE_RENDERER_PATH, "utf8");
  const start = source.indexOf("function resultProvenanceNote");
  const close = source.indexOf("\n  }\n", start);
  const end = close < 0 ? -1 : close + 5;
  assert.ok(start >= 0 && end > start, "provenance disclosure renderer must be present");
  const calls = [];
  const renderer = vm.runInNewContext(
    source.slice(start, end) + "\n resultProvenanceNote",
    {
      O: { int: (value) => String(value) },
      esc: (value) => value,
      t: (key, values) => { calls.push({ key, values }); return key; },
    }
  );
  return { renderer, calls };
}

test("historical provenance disclosure includes excluded, duplicate, and unclassified records", () => {
  const { renderer, calls } = provenanceRenderer();
  const html = renderer({
    total: 100,
    single_source: 70,
    independently_verified: 20,
    coverage_pct: 20,
    conflicts: 4,
    excluded_from_model_use: 80,
    unresolved_duplicate_primary: 3,
    unresolved_duplicate_secondary: 2,
    unclassified: 5,
  });
  assert.match(html, /result_provenance_note/);
  assert.deepEqual(JSON.parse(JSON.stringify(calls[0].values)), {
    single: "70", verified: "20", coverage: "20", conflicts: "4",
    excluded: "80", duplicates: "5", unclassified: "5",
  });
});

test("historical provenance disclosure explicitly reports unavailable snapshots", () => {
  const { renderer, calls } = provenanceRenderer();
  const html = renderer({});
  assert.match(html, /result_provenance_unavailable/);
  assert.equal(calls[0].key, "result_provenance_unavailable");
});
