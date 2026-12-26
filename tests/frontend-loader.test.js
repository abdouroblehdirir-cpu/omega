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
