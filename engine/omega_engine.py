#!/usr/bin/env python3
"""
OMEGA - 2026 prediction engine.

Free, automated, transparent. No API keys, no LLMs, no simulation of results.

Sources (all public, no key):
  - LiveScore public JSON feed: every soccer match per day worldwide
    (fixtures, kickoff UTC times, live status, final scores). Also used as
    the historical results store (last OMEGA_HISTORY_DAYS days).
  - RSS news feeds: BBC Sport, Sky Sports, The Guardian, 90min.

Model: weighted ensemble of 12 statistical views (Dixon-Coles Poisson at five
memory windows, venue-split Poisson, form, attack-only, defence-only, Elo-
Poisson, negative binomial, league baseline). Weights and temperature are
chosen on an out-of-sample holdout (last 30 days of history) by log-loss.

Outputs (in data/):
  index.json, days/YYYY-MM-DD.json, news.json, ledger.json, performance.json

Nothing is backfilled: hit/miss records start with the first prediction that
was published before kickoff.
"""
import concurrent.futures as cf
import csv
import io
import json
import math
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DAYS_DIR = DATA / "days"
CACHE = ROOT / ".cache" / "ls"
CACHE.mkdir(parents=True, exist_ok=True)
DAYS_DIR.mkdir(parents=True, exist_ok=True)

NOW = datetime.now(timezone.utc)
TODAY = (NOW + timedelta(hours=3)).date()  # EAT = UTC+3
PAST_DAYS = 7
FUTURE_DAYS = 7
HISTORY_DAYS = int(os.environ.get("OMEGA_HISTORY_DAYS", "200"))
RHO = -0.05
ENGINE_VERSION = "2.0.0"
LS_HEADERS = {
    "Accept": "application/json",
    "Origin": "https://www.livescore.com",
    "Referer": "https://www.livescore.com/",
    "User-Agent": "Mozilla/5.0 (compatible; OMEGA/2.0; +https://abdouroblehdirir-cpu.github.io/omega)",
}
LS_URL = "https://prod-cdn-public-api.livescore.com/v1/api/app/date/soccer/{d}/0"
RSS_FEEDS = [
    ("BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
    ("Sky Sports", "https://www.skysports.com/rss/11095"),
    ("The Guardian", "https://www.theguardian.com/football/rss"),
    ("90min", "https://www.90min.com/posts.rss"),
]
BLOCK_WORDS = ("esport", "e-sport", "virtual", "simulat", "cyber")
FINAL = {"FT", "AET", "AP", "AWD", "WO"}
OFF = {"Postp.", "Canc.", "Abandoned", "Susp.", "TBD"}


def log(*a):
    print("[omega]", *a, flush=True)


# ------------------------------------------------------------------ fetching

def http_get(url, headers=None, timeout=30, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers or {"User-Agent": LS_HEADERS["User-Agent"]})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.6 * (i + 1))
    log("fetch failed", url, last)
    return None


def fetch_ls_day(d: date):
    key = d.strftime("%Y%m%d")
    dest = CACHE / f"{key}.json"
    stale = d >= NOW.date() - timedelta(days=1)
    raw = None
    if dest.exists() and dest.stat().st_size > 200 and not stale:
        raw = dest.read_bytes()
    else:
        raw = http_get(LS_URL.format(d=key), headers=LS_HEADERS, timeout=30, tries=3)
        if raw:
            try:
                json.loads(raw)
                dest.write_bytes(raw)
            except Exception:  # noqa: BLE001
                raw = None
    if not raw:
        return []
    try:
        j = json.loads(raw)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for stage in j.get("Stages") or []:
        country = (stage.get("Cnm") or "World").strip()
        comp = (stage.get("Snm") or "Football").strip()
        low = (country + " " + comp).lower()
        if any(w in low for w in BLOCK_WORDS):
            continue
        for e in stage.get("Events") or []:
            t1 = (e.get("T1") or [{}])[0]
            t2 = (e.get("T2") or [{}])[0]
            h = (t1.get("Nm") or "").strip()
            a = (t2.get("Nm") or "").strip()
            esd = str(e.get("Esd") or "")
            if not h or not a or len(esd) < 12:
                continue
            try:
                ts = datetime(int(esd[0:4]), int(esd[4:6]), int(esd[6:8]), int(esd[8:10]), int(esd[10:12]),
                              int(esd[12:14]) if len(esd) >= 14 else 0, tzinfo=timezone.utc)
            except Exception:  # noqa: BLE001
                continue
            eps = str(e.get("Eps") or "").strip()
            tr1, tr2 = e.get("Tr1"), e.get("Tr2")
            hs = int(tr1) if tr1 not in (None, "") else None
            as_ = int(tr2) if tr2 not in (None, "") else None
            if eps in FINAL:
                st = "FT"
            elif eps == "HT":
                st = "HT"
            elif eps in OFF or eps.startswith("Postp") or eps.startswith("Canc"):
                st = "OFF"
            elif re.match(r"^\d+'", eps):
                st = "LIVE"
            elif e.get("Epr") == 0 or eps in ("NS", "TBD", ""):
                st = "NS"
            elif hs is not None:
                st = "LIVE"
            else:
                st = "NS"
            out.append({
                "id": str(e.get("Eid") or ""),
                "ts": ts, "c": country, "l": comp, "h": h, "a": a,
                "st": st, "hs": hs, "as": as_,
            })
    return out


def load_all_days():
    start = TODAY - timedelta(days=HISTORY_DAYS + 1)
    end = TODAY + timedelta(days=FUTURE_DAYS + 1)
    dates = []
    d = start
    while d <= end:
        dates.append(d)
        d += timedelta(days=1)
    all_events = []
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(fetch_ls_day, dates):
            all_events.extend(res)
    # dedupe by id
    seen = {}
    for e in all_events:
        if e["id"]:
            seen[e["id"]] = e
    evs = list(seen.values())
    log(f"fetched {len(dates)} days -> {len(evs)} events")
    return evs


# The statistical model lives in omega_model.py (same folder).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from omega_model import *  # noqa: E402,F401,F403


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = s.replace("&amp;", "&").replace("&#039;", "'").replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
    return " ".join(s.split())


def fetch_news():
    items = []
    for source, url in RSS_FEEDS:
        raw = http_get(url, timeout=20, tries=2)
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except Exception:  # noqa: BLE001
            continue
        for it in root.iter("item"):
            title = strip_html(it.findtext("title") or "")
            link = (it.findtext("link") or "").strip()
            pub = it.findtext("pubDate") or ""
            try:
                dt = parsedate_to_datetime(pub)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            except Exception:  # noqa: BLE001
                dt = NOW
            if title and link:
                items.append({"t": title, "u": link, "s": source, "d": dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    items.sort(key=lambda x: x["d"], reverse=True)
    # keep max 3 per source, max 16 total
    seen_src = Counter()
    out = []
    for it in items:
        if seen_src[it["s"]] >= 3:
            continue
        seen_src[it["s"]] += 1
        out.append(it)
        if len(out) >= 16:
            break
    return out


# ------------------------------------------------------------------ main

def r3(x):
    return round(float(x), 3)


def main():
    t0 = time.time()
    log("start", NOW.isoformat(), "EAT today", TODAY.isoformat())
    evs = load_all_days()

    # finished history for training
    matches = []
    for e in evs:
        if e["st"] == "FT" and e["hs"] is not None and e["as"] is not None and e["ts"] < NOW - timedelta(minutes=95):
            key = f"{e['c']}|{e['l']}"
            matches.append((e["ts"].timestamp(), key, e["c"], e["l"], e["h"], e["a"], e["hs"], e["as"]))
    matches.sort(key=lambda m: m[0])
    log(f"history matches: {len(matches)}")
    # dedupe repeated fixtures (same teams same day) keeping first
    ded = []
    seen_fx = set()
    for m in matches:
        k = (m[1], m[4], m[5], int(m[0] // 86400))
        if k in seen_fx:
            continue
        seen_fx.add(k)
        ded.append(m)
    matches = ded

    backtest, preset_name, temp = run_holdout(matches)
    if preset_name is None:
        preset_name, temp = "balanced", 1.0
    weights = PRESETS[preset_name]
    log(f"holdout preset={preset_name} temp={temp} backtest={'ok' if backtest else 'none'}")
    model = Model(matches, NOW.timestamp())
    log(f"model ready: {len(model.comps)} competitions, {len(model.elo)} teams, {time.time()-t0:.1f}s")

    # precompute win rates
    wl = defaultdict(lambda: [0, 0, 0, 0])  # played, wins, draws, losses
    for ts, key, c, l, h, a, hg, ag in matches:
        if ts < NOW.timestamp() - 400 * 86400:
            continue
        wh, wa = wl[h], wl[a]
        wh[0] += 1
        wa[0] += 1
        if hg > ag:
            wh[1] += 1
            wa[3] += 1
        elif hg < ag:
            wa[1] += 1
            wh[3] += 1
        else:
            wh[2] += 1
            wa[2] += 1

    def wr(team):
        rec = wl.get(team)
        if not rec or rec[0] < 3:
            return None
        return r3(rec[1] / rec[0])

    # organise sourced events by EAT date
    by_eat = defaultdict(list)
    by_id = {}
    for e in evs:
        d = (e["ts"] + timedelta(hours=3)).date().isoformat()
        by_eat[d].append(e)
        by_id[e["id"]] = e

    out_days = []
    d0 = TODAY - timedelta(days=PAST_DAYS)
    d1 = TODAY + timedelta(days=FUTURE_DAYS)
    all_day_matches = {}
    for k in range((d1 - d0).days + 1):
        day = d0 + timedelta(days=k)
        ds = day.isoformat()
        day_evs = sorted(by_eat.get(ds, []), key=lambda e: (e["ts"], e["c"], e["l"]))
        modelled = []
        for e in day_evs:
            h, a = e["h"], e["a"]
            if model.team_total.get(h, 0) < 3 or model.team_total.get(a, 0) < 3:
                continue
            key = f"{e['c']}|{e['l']}"
            mk, cs, xh, xa = model.predict(key, h, a, weights, temp)
            pick = pick_from_mk(mk)
            comp = model.comps.get(key)
            cov = 2 if (comp and comp["teams"].get(h, 0) >= 3 and comp["teams"].get(a, 0) >= 3) else 1
            rec = {
                "id": "Ω-" + e["id"],
                "ts": e["ts"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "c": e["c"], "l": e["l"], "h": h, "a": a,
                "st": e["st"],
                "xg": [r3(xh), r3(xa)],
                "wr": [wr(h), wr(a)],
                "pick": pick,
                "mk": mk,
                "cs": cs,
                "cov": cov,
            }
            if e["st"] in ("FT", "HT", "LIVE") and e["hs"] is not None:
                rec["hs"], rec["as"] = e["hs"], e["as"]
            modelled.append(rec)
        day_doc = {
            "date": ds,
            "fx": len(day_evs),
            "mod": len(modelled),
            "unmod": len(day_evs) - len(modelled),
            "retro": ds < TODAY.isoformat(),
            "matches": modelled,
            "updatedAt": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        all_day_matches[ds] = day_doc
        out_days.append({"d": ds, "fx": len(day_evs), "mod": len(modelled)})

    # ---------------- ledger (nothing backfilled)
    ledger_path = DATA / "ledger.json"
    ledger = []
    if ledger_path.exists():
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8")).get("entries", [])
        except Exception:  # noqa: BLE001
            ledger = []
    known = {x["id"]: x for x in ledger}
    # settle
    for ent in ledger:
        if ent.get("s") is not None:
            continue
        e = by_id.get(ent["id"].replace("Ω-", ""))
        if e and e["st"] == "FT" and e["hs"] is not None and e["as"] is not None:
            res = pick_hit(ent["k"], e["hs"], e["as"])
            if res is None:
                ent["s"] = "void"
            else:
                ent["s"] = "hit" if res else "miss"
            ent["hs"], ent["as"] = e["hs"], e["as"]
    # add new published picks (kickoff at least 10 minutes away)
    added = 0
    for ds, doc in all_day_matches.items():
        for m in doc["matches"]:
            if m["id"] in known:
                continue
            ts = datetime.strptime(m["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if ts <= NOW + timedelta(minutes=10):
                continue
            ent = {"id": m["id"], "d": ds, "ts": m["ts"], "c": m["c"], "l": m["l"], "h": m["h"], "a": m["a"],
                   "k": m["pick"][0], "p": m["pick"][1], "s": None}
            if m["st"] in ("FT",) and m.get("hs") is not None:
                continue
            ledger.append(ent)
            known[m["id"]] = ent
            added += 1
    # prune settled entries older than 60 days
    cutoff_d = (TODAY - timedelta(days=60)).isoformat()
    ledger = [x for x in ledger if not (x.get("s") is not None and x["d"] < cutoff_d)]
    ledger.sort(key=lambda x: (x["d"], x["ts"]))
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = ledger_path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"updatedAt": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "entries": ledger},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(ledger_path)
    log(f"ledger: {len(ledger)} entries, settled this run, new={added}")

    # ---------------- performance
    settled = [x for x in ledger if x.get("s") in ("hit", "miss")]
    hits = sum(1 for x in settled if x["s"] == "hit")
    by_fam = defaultdict(lambda: [0, 0, 0.0])
    for x in settled:
        f = family_of(x["k"])
        by_fam[f][1] += 1
        by_fam[f][2] += x["p"]
        if x["s"] == "hit":
            by_fam[f][0] += 1
    cal_b = defaultdict(lambda: [0, 0.0, 0])
    for x in settled:
        b = min(9, int(x["p"] * 10))
        cal_b[b][0] += 1
        cal_b[b][1] += x["p"]
        cal_b[b][2] += 1 if x["s"] == "hit" else 0
    daily = []
    cum_n = cum_h = 0
    for k in range(29, -1, -1):
        ds = (TODAY - timedelta(days=k)).isoformat()
        rows = [x for x in settled if x["d"] == ds]
        hh = sum(1 for x in rows if x["s"] == "hit")
        cum_n += len(rows)
        cum_h += hh
        daily.append({"d": ds, "n": len(rows), "hits": hh,
                      "rate": round(hh / len(rows), 4) if rows else None,
                      "cum": round(cum_h / cum_n, 4) if cum_n else None})
    recent = sorted(settled, key=lambda x: (x["d"], x["ts"]), reverse=True)[:40]
    perf = {
        "generatedAt": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ledger": {
            "settled": len(settled), "hits": hits, "misses": len(settled) - hits,
            "hitRate": round(hits / len(settled), 4) if settled else None,
            "pending": sum(1 for x in ledger if x.get("s") is None),
            "byFamily": [{"f": f, "n": v[1], "hits": v[0], "rate": round(v[0] / v[1], 4) if v[1] else None,
                          "avgConf": round(v[2] / v[1], 4) if v[1] else None}
                         for f, v in sorted(by_fam.items())],
            "calibration": [{"lo": b / 10, "hi": (b + 1) / 10, "n": v[0],
                             "pred": round(v[1] / v[0], 4), "actual": round(v[2] / v[0], 4)}
                            for b, v in sorted(cal_b.items()) if v[0]],
            "daily": daily,
            "recent": [{"d": x["d"], "c": x["c"], "l": x["l"], "h": x["h"], "a": x["a"], "k": x["k"],
                        "p": x["p"], "s": x["s"], "score": f"{x.get('hs')}-{x.get('as')}"
                        if x.get("hs") is not None else None} for x in recent],
        },
        "backtest": backtest,
        "views": VIEW_KEYS,
        "weights": {k: round(v, 2) for k, v in zip(VIEW_KEYS, weights)},
        "preset": preset_name,
        "temperature": temp,
    }

    # ---------------- news
    news_path = DATA / "news.json"
    news = fetch_news()
    if len(news) < 3 and news_path.exists():
        try:
            news = json.loads(news_path.read_text(encoding="utf-8")).get("items", news)
        except Exception:  # noqa: BLE001
            pass
    news_doc = {"updatedAt": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "items": news}
    news_path.write_text(json.dumps(news_doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---------------- write day files + index
    today_doc = all_day_matches[TODAY.isoformat()]
    today_hit = sum(1 for x in settled if x["d"] == TODAY.isoformat() and x["s"] == "hit")
    today_miss = sum(1 for x in settled if x["d"] == TODAY.isoformat() and x["s"] == "miss")
    for ds, doc in all_day_matches.items():
        p = DAYS_DIR / f"{ds}.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(p)
    index = {
        "engine": ENGINE_VERSION,
        "generatedAt": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today": TODAY.isoformat(),
        "tz": "EAT",
        "days": out_days,
        "todayStats": {
            "fixtures": today_doc["fx"], "matches": today_doc["mod"],
            "hit": today_hit, "miss": today_miss,
            "picks": sum(1 for m in today_doc["matches"] if m["pick"][1] >= 0.68),
        },
        "safestMin": 0.80,
        "historyDays": HISTORY_DAYS,
        "model": {"preset": preset_name, "temperature": temp, "views": len(VIEW_KEYS)},
        "ledger": {"settled": len(settled), "hits": hits, "hitRate": perf["ledger"]["hitRate"]},
    }
    ip = DATA / "index.json"
    itmp = ip.with_suffix(".tmp")
    itmp.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    itmp.replace(ip)
    pp = DATA / "performance.json"
    ptmp = pp.with_suffix(".tmp")
    ptmp.write_text(json.dumps(perf, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ptmp.replace(pp)
    log(f"done in {time.time()-t0:.1f}s: today fx={today_doc['fx']} mod={today_doc['mod']} hit={today_hit} miss={today_miss}")


if __name__ == "__main__":
    main()
