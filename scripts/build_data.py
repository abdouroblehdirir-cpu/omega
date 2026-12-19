#!/usr/bin/env python3
"""OMEGA free-source data builder.

No credentials. No fabricated fixtures. No fabricated outcomes.
Every sourced pre-match fixture gets a transparent statistical forecast.
"""
import concurrent.futures
import datetime as dt
import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)
CACHE = ROOT / ".cache" / "livescore"
CACHE.mkdir(parents=True, exist_ok=True)
UTC = dt.timezone.utc
EAT = dt.timezone(dt.timedelta(hours=3))
NOW = dt.datetime.now(UTC)
TODAY = NOW.astimezone(EAT).date()
URL = "https://prod-cdn-public-api.livescore.com/v1/api/app/date/soccer/{}/0"
HEAD = {
    "Accept": "application/json",
    "Origin": "https://www.livescore.com",
    "Referer": "https://www.livescore.com/",
    "User-Agent": "Mozilla/5.0 (compatible; OMEGA/4.0)",
}

CORE_MARKETS = [
    "home", "draw", "away", "dc1x", "dc12", "dcx2",
    "btts", "btts_no", "over15", "under15", "over25", "under25", "over35", "under35",
]
MARKETS = CORE_MARKETS + [
    "dnb_home", "dnb_away", "over45", "under45",
    "home_over05", "home_over15", "away_over05", "away_over15",
    "home_cs", "away_cs",
]
VIEW_WINDOWS = (21, 35, 60, 90, 120, 180)
PRIOR_WEIGHT = 5.0


def eat_date(value):
    """Return the East Africa Time calendar date for an ISO kickoff timestamp."""
    try:
        return dt.datetime.fromisoformat(str(value)).astimezone(EAT).date().isoformat()
    except Exception:
        return str(value or "")[:10]


def get(url, headers=None):
    try:
        req = urllib.request.Request(url, headers=headers or {"User-Agent": "OMEGA/4.0"})
        with urllib.request.urlopen(req, timeout=22) as r:
            return r.read()
    except Exception as e:
        print("SOURCE_UNAVAILABLE", url, str(e)[:160])
        return None


def fetch_day(day):
    key = day.strftime("%Y%m%d")
    cache = CACHE / (key + ".json")
    raw = cache.read_bytes() if day < TODAY - dt.timedelta(days=3) and cache.exists() else get(URL.format(key), HEAD)
    if not raw:
        return []
    try:
        cache.write_bytes(raw)
    except OSError:
        pass
    try:
        j = json.loads(raw)
    except Exception:
        return []
    out = []
    for stage in j.get("Stages") or []:
        country = (stage.get("Cnm") or "World").strip()
        league = (stage.get("Snm") or "Football").strip()
        if re.search(r"esport|e-sport|virtual|simulat|cyber", country + " " + league, re.I):
            continue
        for e in stage.get("Events") or []:
            t1 = (e.get("T1") or [{}])[0]
            t2 = (e.get("T2") or [{}])[0]
            home = (t1.get("Nm") or "").strip()
            away = (t2.get("Nm") or "").strip()
            stamp = str(e.get("Esd") or "")
            if not home or not away or len(stamp) < 12:
                continue
            try:
                kick = dt.datetime.strptime(stamp[:14].ljust(14, "0"), "%Y%m%d%H%M%S").replace(tzinfo=UTC)
            except Exception:
                continue
            status = str(e.get("Eps") or "NS")
            h = e.get("Tr1")
            a = e.get("Tr2")
            final = status in ("FT", "AET", "AP", "AWD", "WO")
            in_play = status == "HT" or bool(re.match(r"^\d+(?:\+\d+)?'", status))
            out.append({
                "id": str(e.get("Eid") or ""),
                "kick": kick,
                "country": country,
                "competition": league,
                "home": home,
                "away": away,
                "status": "FT" if final else ("LIVE" if in_play else ("OFF" if status.startswith(("Postp", "Canc")) else "NS")),
                "phase": status if in_play else "",
                "hg": int(h) if h not in (None, "") else None,
                "ag": int(a) if a not in (None, "") else None,
            })
    return out


def poisson(lam, k):
    return math.exp(-lam) * (lam ** k) / math.factorial(k)


def market_probs(lh, la):
    """Build a 0-10 scoreline grid and read every market from it."""
    h = [poisson(lh, i) for i in range(11)]
    a = [poisson(la, i) for i in range(11)]
    total = sum(h) * sum(a)
    p = defaultdict(float)
    scores = []
    for i, ph in enumerate(h):
        for j, pa in enumerate(a):
            z = ph * pa / total
            scores.append((z, i, j))
            if i > j:
                p["home"] += z
            elif i == j:
                p["draw"] += z
            else:
                p["away"] += z
            if i >= j:
                p["dc1x"] += z
            if i != j:
                p["dc12"] += z
            if i <= j:
                p["dcx2"] += z
            if i > j:
                p["dnb_home"] += z
            if i < j:
                p["dnb_away"] += z
            if i > 0 and j > 0:
                p["btts"] += z
            else:
                p["btts_no"] += z
            goals = i + j
            if goals >= 2:
                p["over15"] += z
            else:
                p["under15"] += z
            if goals >= 3:
                p["over25"] += z
            else:
                p["under25"] += z
            if goals >= 4:
                p["over35"] += z
            else:
                p["under35"] += z
            if goals >= 5:
                p["over45"] += z
            else:
                p["under45"] += z
            if i >= 1:
                p["home_over05"] += z
            if i >= 2:
                p["home_over15"] += z
            if j >= 1:
                p["away_over05"] += z
            if j >= 2:
                p["away_over15"] += z
            if j == 0:
                p["home_cs"] += z
            if i == 0:
                p["away_cs"] += z
    scores.sort(reverse=True)
    return {k: round(p[k], 4) for k in MARKETS}, [
        {"score": f"{i}-{j}", "probability": round(z, 4)} for z, i, j in scores[:3]
    ]


def settle_market(market, hg, ag):
    """Return True/False, or None when a market pushes (draw no bet)."""
    if market == "home":
        return hg > ag
    if market == "draw":
        return hg == ag
    if market == "away":
        return hg < ag
    if market == "dc1x":
        return hg >= ag
    if market == "dc12":
        return hg != ag
    if market == "dcx2":
        return hg <= ag
    if market == "dnb_home":
        return True if hg > ag else (None if hg == ag else False)
    if market == "dnb_away":
        return True if hg < ag else (None if hg == ag else False)
    if market == "btts":
        return hg > 0 and ag > 0
    if market == "btts_no":
        return not (hg > 0 and ag > 0)
    if market == "over15":
        return hg + ag >= 2
    if market == "under15":
        return hg + ag <= 1
    if market == "over25":
        return hg + ag >= 3
    if market == "under25":
        return hg + ag <= 2
    if market == "over35":
        return hg + ag >= 4
    if market == "under35":
        return hg + ag <= 3
    if market == "over45":
        return hg + ag >= 5
    if market == "under45":
        return hg + ag <= 4
    if market == "home_over05":
        return hg >= 1
    if market == "home_over15":
        return hg >= 2
    if market == "away_over05":
        return ag >= 1
    if market == "away_over15":
        return ag >= 2
    if market == "home_cs":
        return ag == 0
    if market == "away_cs":
        return hg == 0
    return None


def rss():
    feeds = [
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
        ("Sky Sports", "https://www.skysports.com/rss/11095"),
        ("The Guardian", "https://www.theguardian.com/football/rss"),
    ]
    items = []
    seen = set()
    for source, url in feeds:
        raw = get(url)
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except Exception:
            continue
        for item in root.iter("item"):
            title = re.sub(r"<[^>]+>", " ", item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if title and link and link not in seen:
                seen.add(link)
                try:
                    pub = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
                except Exception:
                    pub = None
                items.append({"title": title, "url": link, "source": source, "publishedAt": pub})
    return items[:14]


def build_performance(ledger):
    settled = [x for x in ledger if x.get("settled") and x.get("actualScore") and x.get("markets")]
    top_picks = []
    for x in settled:
        top = x.get("topPick")
        if not top or not top.get("market"):
            continue
        result = settle_market(top["market"], x["actualScore"][0], x["actualScore"][1])
        if result is None:
            continue
        top_picks.append((x, top, result))
    hits = sum(1 for _, _, r in top_picks if r)
    misses = len(top_picks) - hits
    rate = round(hits / len(top_picks), 4) if top_picks else None

    by_market = []
    for market in MARKETS:
        rows = []
        for x, _, _ in top_picks:
            if market not in x["markets"]:
                continue
            r = settle_market(market, x["actualScore"][0], x["actualScore"][1])
            if r is not None:
                rows.append(r)
        if rows:
            by_market.append({
                "market": market,
                "settled": len(rows),
                "hits": sum(1 for r in rows if r),
                "rate": round(sum(1 for r in rows if r) / len(rows), 4),
            })

    buckets = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
    calibration = []
    for lo, hi in buckets:
        rows = [(top, r) for x, top, r in top_picks if lo <= top.get("probability", 0) < hi]
        if rows:
            calibration.append({
                "label": f"{int(lo * 100)}-{int(min(hi, 1) * 100)}%",
                "settled": len(rows),
                "hits": sum(1 for _, r in rows if r),
                "rate": round(sum(1 for _, r in rows if r) / len(rows), 4),
            })

    daily = []
    for day in sorted({eat_date(x["kickoff"]) for x, _, _ in top_picks})[-30:]:
        rows = [r for x, _, r in top_picks if eat_date(x["kickoff"]) == day]
        daily.append({
            "date": day,
            "settled": len(rows),
            "hits": sum(1 for r in rows if r),
            "rate": round(sum(1 for r in rows if r) / len(rows), 4) if rows else None,
        })
    running_hits = 0
    running_total = 0
    for row in daily:
        running_hits += row["hits"]
        running_total += row["settled"]
        row["cumulative"] = round(running_hits / running_total, 4) if running_total else None

    recent = []
    for x, top, r in sorted(top_picks, key=lambda z: z[0]["kickoff"], reverse=True)[:18]:
        recent.append({
            "kickoff": x["kickoff"],
            "country": x.get("country", "—"),
            "competition": x.get("competition", "—"),
            "home": x.get("home", "—"),
            "away": x.get("away", "—"),
            "score": x["actualScore"],
            "topPick": top,
            "hit": r,
        })

    brier = None
    logloss = None
    outcome_rows = [x for x in settled if x.get("probabilities") and x.get("actualOutcome") in ("home", "draw", "away")]
    if outcome_rows:
        brier = sum(
            sum((x["probabilities"][k] - (1 if x["actualOutcome"] == k else 0)) ** 2 for k in ("home", "draw", "away")) / 3
            for x in outcome_rows
        ) / len(outcome_rows)
        logloss = sum(-math.log(max(1e-9, x["probabilities"][x["actualOutcome"]])) for x in outcome_rows) / len(outcome_rows)

    return {
        "settled": len(top_picks),
        "hit": hits,
        "miss": misses,
        "topPickHitRate": rate,
        "brier": round(brier, 4) if brier is not None else None,
        "logLoss": round(logloss, 4) if logloss is not None else None,
        "byMarket": by_market,
        "calibration": calibration,
        "daily": daily,
        "recent": recent,
        "reconciledAt": NOW.isoformat() if top_picks else None,
    }


def main():
    ledger_path = OUT / "ledger.json"
    try:
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    except Exception:
        ledger = []
    try:
        previous = json.loads((OUT / "index.json").read_text(encoding="utf-8"))
    except Exception:
        previous = {}
    previous_matches = {
        m.get("id"): m for day in previous.get("days", []) for m in day.get("matches", [])
    }
    previous_news = previous.get("news", [])

    # Restore fields that older ledger rows may lack without changing their published probabilities.
    for record in ledger:
        prior = previous_matches.get(record.get("id"))
        if prior and not record.get("markets"):
            for key in ("country", "competition", "home", "away", "ts", "markets", "expectedGoals", "picks", "coverage", "history"):
                if key in prior:
                    record[key] = prior[key]
        if record.get("coverage") in ("12 statistical views", "Both teams · all markets"):
            record["coverage"] = "full"

    # Fetch 180 past days (history) plus 14 future days (fixtures). The published calendar
    # starts at the first genuinely published pre-match forecast; nothing is backfilled.
    fetch_start = TODAY - dt.timedelta(days=180)
    fetch_end = TODAY + dt.timedelta(days=14)
    dates = [fetch_start + dt.timedelta(days=i) for i in range((fetch_end - fetch_start).days + 1)]
    events = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for batch in pool.map(fetch_day, dates):
            events.extend(batch)
    byid = {e["id"]: e for e in events if e["id"]}
    events = list(byid.values())

    hist = [
        e for e in events
        if e["status"] == "FT" and e["hg"] is not None and e["ag"] is not None
        and e["kick"] < NOW - dt.timedelta(minutes=90)
    ]
    teams = defaultdict(list)
    leagues = defaultdict(list)
    for e in hist:
        teams[e["home"]].append((e["kick"], e["hg"], e["ag"], "H", e["competition"]))
        teams[e["away"]].append((e["kick"], e["ag"], e["hg"], "A", e["competition"]))
        leagues[e["competition"]].append((e["hg"], e["ag"]))

    if hist:
        global_home = sum(e["hg"] for e in hist) / len(hist)
        global_away = sum(e["ag"] for e in hist) / len(hist)
    else:
        global_home, global_away = 1.45, 1.15
    global_home = max(0.6, global_home)
    global_away = max(0.5, global_away)
    global_avg = (global_home + global_away) / 2
    # Auto-calibrated home edge from the current 180-day goal sample.
    home_edge = max(0.95, min(1.30, global_home / max(0.2, global_away)))
    home_factor = max(0.98, min(1.22, 1 + (home_edge - 1) * 0.55))
    away_factor = max(0.84, min(1.02, 1 - (home_edge - 1) * 0.40))

    def league_base(comp, venue):
        prior = leagues.get(comp, [])
        if len(prior) >= 8:
            mh = sum(x[0] for x in prior) / len(prior)
            ma = sum(x[1] for x in prior) / len(prior)
        else:
            mh, ma = global_home, global_away
        if venue == "H":
            return mh, ma
        if venue == "A":
            return ma, mh
        return (mh + ma) / 2, (mh + ma) / 2

    def rate(team, venue, comp, days):
        cut = NOW - dt.timedelta(days=days)
        sample = [x for x in teams[team] if x[0] >= cut and (venue == "*" or x[3] == venue)]
        base_for, base_against = league_base(comp, venue)
        gf = (sum(x[1] for x in sample) + PRIOR_WEIGHT * base_for) / (len(sample) + PRIOR_WEIGHT)
        ga = (sum(x[2] for x in sample) + PRIOR_WEIGHT * base_against) / (len(sample) + PRIOR_WEIGHT)
        return gf, ga, len(sample)

    def coverage_for(home, away, competition):
        """Coverage rule, shared by new forecasts and metadata repair for older ledger rows."""
        home_overall = rate(home, "*", competition, 180)[2]
        home_venue = rate(home, "H", competition, 180)[2]
        away_overall = rate(away, "*", competition, 180)[2]
        away_venue = rate(away, "A", competition, 180)[2]
        full = min(home_overall, away_overall) >= 5 and min(home_venue, away_venue) >= 2
        return (
            "full" if full else "baseline",
            "12-view ensemble" if full else "baseline prior",
            {
                "homeOverall": home_overall,
                "homeVenue": home_venue,
                "awayOverall": away_overall,
                "awayVenue": away_venue,
            },
        )

    def forecast(e):
        """Twelve deterministic statistical views: 6 windows x 2 venue treatments."""
        views = []
        for days in VIEW_WINDOWS:
            # View A: overall form for both teams.
            hf, hc, _ = rate(e["home"], "*", e["competition"], days)
            af, ac, _ = rate(e["away"], "*", e["competition"], days)
            lh = ((hf + ac) / 2) * home_factor
            la = ((af + hc) / 2) * away_factor
            views.append((lh, la))
            # View B: home form for the home team, away form for the away team.
            hf, hc, _ = rate(e["home"], "H", e["competition"], days)
            af, ac, _ = rate(e["away"], "A", e["competition"], days)
            lh = ((hf + ac) / 2) * home_factor
            la = ((af + hc) / 2) * away_factor
            views.append((lh, la))

        # Coverage uses the longest window, separated by overall and venue.
        cov, mdl, history = coverage_for(e["home"], e["away"], e["competition"])

        lh = max(0.20, min(4.20, sum(v[0] for v in views) / len(views)))
        la = max(0.20, min(4.20, sum(v[1] for v in views) / len(views)))
        markets, correct_scores = market_probs(lh, la)
        picks = [
            {"market": k, "probability": markets[k]}
            for k in sorted(CORE_MARKETS, key=lambda k: markets[k], reverse=True)[:3]
        ]
        return {
            "markets": markets,
            "correctScores": correct_scores,
            "expectedGoals": [round(lh, 2), round(la, 2)],
            "picks": picks,
            "topPick": picks[0],
            "coverage": cov,
            "model": mdl,
            "history": history,
        }

    # Repair legacy ledger metadata. Some early rows stored a compact history, no model name,
    # or lost their coverage label in an older upgrade pass. Recompute coverage metadata with
    # the same rule as every other fixture. Published markets, picks and first publication
    # times are never changed here.
    for record in ledger:
        record_history = record.get("history")
        cov = record.get("coverage")
        mdl = record.get("model")
        inconsistent = (
            isinstance(record_history, list) or not mdl or cov not in ("full", "baseline")
            or ((mdl == "12-view ensemble") != (cov == "full"))
        )
        if inconsistent:
            cov2, mdl2, hist2 = coverage_for(record.get("home", ""), record.get("away", ""), record.get("competition", ""))
            record["coverage"], record["model"], record["history"] = cov2, mdl2, hist2

    def top_pick_for(record):
        markets = record.get("markets") or {}
        best = None
        for k in CORE_MARKETS:
            if k in markets and (best is None or markets[k] > best["probability"]):
                best = {"market": k, "probability": markets[k]}
        return best

    # Upgrade pre-kickoff rows from older schema: add newer markets before kickoff only.
    for record in ledger:
        if record.get("settled"):
            continue
        kick = None
        try:
            kick = dt.datetime.fromisoformat(record.get("kickoff"))
        except Exception:
            pass
        if kick and kick <= NOW:
            continue
        eg = record.get("expectedGoals")
        if not eg or len(eg) != 2:
            continue
        markets, correct_scores = market_probs(float(eg[0]), float(eg[1]))
        old = record.get("markets") or {}
        merged = dict(markets)
        # Preserve every previously published core probability exactly.
        for k, v in old.items():
            if k in merged:
                merged[k] = v
        record["markets"] = merged
        record["correctScores"] = correct_scores
        picks = [
            {"market": k, "probability": merged[k]}
            for k in sorted(CORE_MARKETS, key=lambda k: merged[k], reverse=True)[:3]
        ]
        record["picks"] = picks
        record["topPick"] = picks[0]
        if record.get("coverage") in ("full", "12 statistical views", "Both teams · all markets"):
            record["coverage"] = "full"
        elif record.get("coverage"):
            record["coverage"] = "baseline"

    # Settle every resolved published forecast, all markets, from the final score.
    for record in ledger:
        if record.get("settled"):
            event = byid.get(record.get("id"))
            if event and event["status"] == "FT" and event["hg"] is not None and event["ag"] is not None:
                record.setdefault("actualScore", [event["hg"], event["ag"]])
            if not record.get("actualScore"):
                continue
        else:
            event = byid.get(record.get("id"))
            if not (event and event["status"] == "FT" and event["hg"] is not None and event["ag"] is not None):
                continue
            record["actualScore"] = [event["hg"], event["ag"]]
            hg, ag = event["hg"], event["ag"]
            record["actualOutcome"] = "home" if hg > ag else ("away" if hg < ag else "draw")
            record["settled"] = True
            record["settledAt"] = NOW.isoformat()
        hg, ag = record["actualScore"]
        record["actualOutcome"] = "home" if hg > ag else ("away" if hg < ag else "draw")
        record["hit"] = record.get("predictedOutcome") == record["actualOutcome"]
        record["topPick"] = record.get("topPick") or top_pick_for(record)
        if record.get("topPick"):
            record["topHit"] = settle_market(record["topPick"]["market"], hg, ag)

    # Publish pre-match forecasts. Every sourced NS fixture gets one, with coverage stated.
    archive_start = TODAY
    for record in ledger:
        try:
            kd = dt.datetime.fromisoformat(record["kickoff"]).astimezone(EAT).date()
            archive_start = min(archive_start, kd)
        except Exception:
            pass
    end = TODAY + dt.timedelta(days=14)
    bydate = defaultdict(list)
    bylive = defaultdict(list)
    source_ids = defaultdict(set)
    existing_ids = {x.get("id") for x in ledger}

    for e in events:
        d = e["kick"].astimezone(EAT).date()
        if archive_start <= d <= end:
            source_ids[d].add(e["id"])
        if archive_start <= d <= end and e["status"] == "LIVE":
            live_row = {
                "id": e["id"], "ts": e["kick"].isoformat(), "country": e["country"],
                "competition": e["competition"], "home": e["home"], "away": e["away"],
                "status": "LIVE",
            }
            if e["hg"] is not None and e["ag"] is not None:
                live_row["score"] = [e["hg"], e["ag"]]
            if e.get("phase"):
                live_row["phase"] = e["phase"]
            bylive[d].append(live_row)
        if archive_start <= d <= end and e["status"] == "NS" and e["kick"] > NOW:
            # Published forecasts come from the ledger below, unchanged. Only a genuinely
            # new fixture gets a fresh forecast and a new ledger row.
            if e["id"] in existing_ids:
                continue
            m = forecast(e)
            ledger.append({
                "id": e["id"], "kickoff": e["kick"].isoformat(), "publishedAt": NOW.isoformat(),
                "country": e["country"], "competition": e["competition"],
                "home": e["home"], "away": e["away"], "ts": e["kick"].isoformat(),
                "markets": m["markets"], "correctScores": m["correctScores"],
                "expectedGoals": m["expectedGoals"], "picks": m["picks"],
                "topPick": m["topPick"], "coverage": m["coverage"], "model": m["model"],
                "history": m["history"], "predictedOutcome": max(("home", "draw", "away"), key=lambda k: m["markets"][k]),
                "probabilities": {k: m["markets"][k] for k in ("home", "draw", "away")},
                "settled": False,
            })
            existing_ids.add(e["id"])
            bydate[d].append({
                "id": e["id"], "ts": e["kick"].isoformat(), "country": e["country"],
                "competition": e["competition"], "home": e["home"], "away": e["away"],
                "status": "NS", **m,
            })

    # Fold every published ledger row into its calendar day. Past days only contain
    # forecasts that really existed before kickoff.
    for record in ledger:
        if not record.get("markets") or not record.get("kickoff"):
            continue
        try:
            kick = dt.datetime.fromisoformat(record["kickoff"])
        except Exception:
            continue
        day = kick.astimezone(EAT).date()
        if not (archive_start <= day <= end) or any(x.get("id") == record.get("id") for x in bydate[day]):
            continue
        event = byid.get(record.get("id"))
        status = event["status"] if event else ("FT" if record.get("settled") else "NS")
        bydate[day].append({
            "id": record["id"], "ts": record.get("ts", record["kickoff"]), "country": record.get("country", "—"),
            "competition": record.get("competition", "—"), "home": record.get("home", "—"), "away": record.get("away", "—"),
            "status": status, "markets": record["markets"],
            "correctScores": record.get("correctScores", []), "expectedGoals": record.get("expectedGoals", []),
            "picks": record.get("picks", []), "topPick": record.get("topPick") or top_pick_for(record),
            "coverage": "full" if record.get("coverage") in ("full", "12 statistical views", "Both teams · all markets") else "baseline",
            "model": record.get("model", "12-view ensemble"),
            "history": record.get("history", {}), "outcome": record.get("actualOutcome"),
            "actualScore": record.get("actualScore"), "topHit": record.get("topHit"),
        })

    days = []
    d = archive_start
    while d <= end:
        matches = sorted(bydate[d], key=lambda x: x["ts"])
        full = sum(1 for m in matches if m.get("coverage") == "full")
        base = len(matches) - full
        live = bylive[d]
        # A day's fixture count is every match known for that day: live feed rows plus
        # published forecasts still dated that day (a finished match can leave the feed).
        day_ids = set(source_ids[d]) | {m["id"] for m in matches}
        days.append({
            "date": d.isoformat(), "fixtures": len(day_ids), "predictions": len(matches),
            "modelled": full, "baseline": base, "unmodelled": 0,
            "matches": matches, "live": live,
        })
        d += dt.timedelta(days=1)

    performance = build_performance(ledger)
    today_day = next((x for x in days if x["date"] == TODAY.isoformat()), None)
    today_settled_today = [x for x in ledger if x.get("settled") and eat_date(x.get("kickoff")) == TODAY.isoformat() and x.get("topHit") is not None]
    today_hits = sum(1 for x in today_settled_today if x.get("topHit"))
    today_misses = len(today_settled_today) - today_hits

    news = rss()
    if not news:
        news = previous_news

    today_matches = today_day["matches"] if today_day else []
    today_fixture_ids = set(source_ids[TODAY]) | {m["id"] for m in today_matches}

    payload = {
        "version": "4.1.0",
        "model": "OMEGA 4.1 / 12-view Poisson ensemble",
        "source": "LiveScore public match feed + BBC Sport, Sky Sports and The Guardian RSS feeds",
        "updatedAt": NOW.isoformat(),
        "timezone": "Africa/Nairobi (EAT, UTC+3)",
        "historyMatches": len(hist),
        "archiveStart": archive_start.isoformat(),
        "today": {
            "date": TODAY.isoformat(),
            "fixtures": len(today_fixture_ids),
            "predictions": len(today_matches),
            "modelled": today_day["modelled"] if today_day else 0,
            "baseline": today_day["baseline"] if today_day else 0,
            "hit": today_hits,
            "miss": today_misses,
            "live": len(today_day["live"]) if today_day else 0,
        },
        "calibration": {
            "historyWindowDays": 180,
            "views": 12,
            "windows": list(VIEW_WINDOWS),
            "coreMarkets": len(CORE_MARKETS),
            "markets": len(MARKETS),
            "priorWeight": PRIOR_WEIGHT,
            "homeFactor": round(home_factor, 4),
            "awayFactor": round(away_factor, 4),
            "globalHomeGoals": round(global_home, 3),
            "globalAwayGoals": round(global_away, 3),
        },
        "days": days,
        "news": news,
        "performance": performance,
    }
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (OUT / "index.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print("OMEGA_BUILD", json.dumps({
        "history": len(hist), "todayFixtures": payload["today"]["fixtures"],
        "todayPredictions": payload["today"]["predictions"], "todayFull": payload["today"]["modelled"],
        "todayBaseline": payload["today"]["baseline"], "days": len(days),
        "settled": performance["settled"], "hitRate": performance["topPickHitRate"],
    }))


if __name__ == "__main__":
    main()
