"""Openfootball fixtures, team resolution, LiveScore feed and news loaders for OMEGA."""
from omega_data import *  # noqa: F401,F403

def load_openfootball():
    fixtures = []
    for lg in LEAGUES:
        if not lg.get("of"):
            continue
        code, of = lg["code"], lg["of"]
        url = f"https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/{of}.json"
        dest = OF_DIR / f"2026-27_{of}.json"
        if REFRESH or not dest.exists() or dest.stat().st_size < 2000:
            if not fetch(url, dest, refresh=True):
                continue
        try:
            d = json.loads(dest.read_text(encoding="utf-8"))
        except Exception:
            continue
        for m in d.get("matches", []):
            date_s = m.get("date")
            if not date_s or date_s < SNAPSHOT_DATE:
                continue
            if m.get("score") and m["score"].get("ft"):
                continue
            h_raw, a_raw = m.get("team1", ""), m.get("team2", "")
            h = ALIASES.get(code, {}).get(h_raw, h_raw)
            a = ALIASES.get(code, {}).get(a_raw, a_raw)
            mr = re.search(r"(\d+)", m.get("round", "") or "")
            fixtures.append({
                "lg": code, "r": int(mr.group(1)) if mr else None, "d": date_s,
                "t": (m.get("time") or "").strip(), "h": h, "a": a,
                "h_raw": h_raw, "a_raw": a_raw, "src": "openfootball", "tz": "local",
            })
    log(f"openfootball: {len(fixtures)} upcoming fixtures")
    return fixtures


# ---------------------------------------------------------------- openfootball alias helpers

OF_ALIAS_REV = {}
for _code, _mp in ALIASES.items():
    for _raw, _short in _mp.items():
        OF_ALIAS_REV.setdefault(_code, {}).setdefault(norm_name(_short), norm_name(_raw))


# ---------------------------------------------------------------- team resolution (free-text -> league team)

_BASE_NOISE = {"fc", "afc", "cf", "sc", "ac", "club", "calcio", "football", "the", "sv", "vfb", "vfl", "tsg", "sk", "fk", "bk", "if", "ik", "ks", "krc", "rsc", "spvgg", "tsv", "vvv", "vv", "cd", "ca", "ud", "rcd", "sd", "ssc", "acf", "as", "rc", "ogc", "aj", "es", "us", "ss"}
_NAME_ALIAS = {
    "man": "manchester", "spurs": "tottenham", "wolves": "wolverhampton", "koln": "koln", "cologne": "koln",
    "gladbach": "m gladbach", "ein frankfurt": "eintracht frankfurt", "psg": "paris sg",
    "paris saint germain": "paris sg", "st etienne": "saint etienne", "internazionale": "inter",
    "inter milan": "inter", "sporting cp": "sp lisbon", "sporting lisbon": "sp lisbon", "braga": "sp braga",
    "az": "az alkmaar", "az alkmaar": "az alkmaar", "den haag": "den haag", "ado den haag": "den haag",
    "cambuur": "cambuur", "milton keynes dons": "mk dons", "mk dons": "mk dons",
    "hamburger sv": "hamburg", "hamburg sv": "hamburg", "hamburger": "hamburg",
    "istanbul basaksehir": "basaksehir", "basaksehir": "basaksehir",
    "real betis": "betis", "real betis balompie": "betis", "real sociedad": "sociedad",
    "real sociedad de futbol": "sociedad", "athletic bilbao": "ath bilbao", "athletic club": "ath bilbao",
    "atletico madrid": "ath madrid", "atletico de madrid": "ath madrid", "club atletico de madrid": "ath madrid",
    "celta vigo": "celta", "rc celta": "celta", "rc celta de vigo": "celta",
    "rayo vallecano": "vallecano", "deportivo la coruna": "la coruna", "deportivo": "la coruna",
    "espanyol": "espanol", "rcd espanyol": "espanol", "real racing club": "santander", "racing santander": "santander",
    "real valladolid": "valladolid", "real oviedo": "oviedo", "real zaragoza": "zaragoza",
    "munchen glabbach": "m gladbach", "monchengladbach": "m gladbach", "borussia m gladbach": "m gladbach",
    "borussia monchengladbach": "m gladbach", "dortmund": "dortmund", "bayer leverkusen": "leverkusen",
    "bayern munchen": "bayern munich", "fc bayern munchen": "bayern munich", "fc bayern": "bayern munich",
    "union berlin": "union berlin", "fc union berlin": "union berlin", "mainz 05": "mainz", "1 fsv mainz 05": "mainz",
    "fc schalke 04": "schalke 04", "schalke": "schalke 04", "werder bremen": "werder bremen",
    "wolverhampton wanderers": "wolverhampton", "wolverhampton": "wolverhampton",
    "newcastle": "newcastle", "nottingham forest": "nott m forest", "nott m forest": "nott m forest",
    "tottenham hotspur": "tottenham", "brighton and hove albion": "brighton", "brighton hove albion": "brighton",
    "manchester utd": "man united", "man utd": "man united", "manchester united": "man united",
    "manchester city": "man city", "leeds": "leeds", "leeds united": "leeds", "hull": "hull", "hull city": "hull",
    "coventry": "coventry", "coventry city": "coventry", "ipswich": "ipswich", "ipswich town": "ipswich",
    "west ham": "west ham", "west ham united": "west ham", "west brom": "west brom", "west bromwich albion": "west brom",
    "sheffield utd": "sheffield united", "sheffield united": "sheffield united", "qpr": "qpr", "queens park rangers": "qpr",
    "preston": "preston", "preston north end": "preston", "blackburn": "blackburn", "blackburn rovers": "blackburn",
    "bolton": "bolton", "bolton wanderers": "bolton", "wigan": "wigan", "wigan athletic": "wigan",
    "bristol city": "bristol city", "birmingham": "birmingham", "birmingham city": "birmingham",
    "cardiff": "cardiff", "cardiff city": "cardiff", "swansea": "swansea", "swansea city": "swansea",
    "stoke": "stoke", "stoke city": "stoke", "norwich": "norwich", "norwich city": "norwich",
    "watford": "watford", "southampton": "southampton", "charlton": "charlton", "charlton athletic": "charlton",
    "derby": "derby", "derby county": "derby", "lincoln": "lincoln", "lincoln city": "lincoln",
    "wrexham": "wrexham", "middlesbrough": "middlesbrough", "millwall": "millwall", "portsmouth": "portsmouth",
    "rotherham": "rotherham", "rotherham united": "rotherham", "stockport": "stockport", "stockport county": "stockport",
    "peterborough": "peterborough", "peterborough united": "peterborough", "oxford": "oxford", "oxford united": "oxford",
    "wanderers": "wanderers", "mk dons": "mk dons",
    "feyenoord": "feyenoord", "feyenoord rotterdam": "feyenoord", "psv": "psv eindhoven", "psv eindhoven": "psv eindhoven",
    "ajax": "ajax", "afc ajax": "ajax", "utrecht": "utrecht", "fc utrecht": "utrecht", "twente": "twente",
    "fc twente": "twente", "heerenveen": "heerenveen", "sc heerenveen": "heerenveen", "groningen": "groningen",
    "nec": "nijmegen", "nec nijmegen": "nijmegen", "nijmegen": "nijmegen", "zwolle": "zwolle", "pec zwolle": "zwolle",
    "sparta rotterdam": "sparta rotterdam", "excelsior": "excelsior", "sbv excelsior": "excelsior",
    "for sitard": "for sittard", "fortuna sittard": "for sittard", "go ahead eagles": "go ahead eagles",
    "willem ii": "willem ii", "telstar": "telstar",
    "porto": "porto", "fc porto": "porto", "benfica": "benfica", "sl benfica": "benfica", "sport benfica": "benfica",
    "sporting": "sp lisbon", "sporting portugal": "sp lisbon", "sp lisbon": "sp lisbon",
    "say": "sp braga", "sc braga": "sp braga", "sp braga": "sp braga", "vitoria guimaraes": "guimaraes",
    "guimaraes": "guimaraes", "famalicao": "famalicao", "fc famalicao": "famalicao", "moreirense": "moreirense",
    "estoril": "estoril", "gd estoril": "estoril", "rio ave": "rio ave", "gil vicente": "gil vicente",
    "arouca": "arouca", "santa clara": "santa clara", "nacional": "nacional", "casa pia": "casa pia",
    "estrela": "estrela", "estrela amadora": "estrela", "alverca": "alverca", "maritimo": "maritimo",
    "academico viseu": "academico viseu",
}


def base_name(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[/'’`.,()]", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    toks = [t for t in s.split() if t not in _BASE_NOISE]
    return " ".join(toks)


def match_key(name):
    n = base_name(name)
    if n in _NAME_ALIAS:
        return _NAME_ALIAS[n]
    toks = n.split()
    if len(toks) > 1 and toks[0] in ("man",):
        return " ".join(["manchester"] + toks[1:])
    return n


# LiveScore stage (country, competition) -> our league code
_STAGE_PATTERNS = [
    ("england", "premier league", "E0"), ("england", "championship", "E1"), ("england", "league 1", "E2"),
    ("england", "league 2", "E3"), ("england", "national league", "EC"),
    ("scotland", "premiership", "SC0"), ("scotland", "championship", "SC1"), ("scotland", "league 1", "SC2"),
    ("scotland", "league 2", "SC3"),
    ("spain", "laliga 2", "SP2"), ("spain", "laliga", "SP1"), ("spain", "segunda", "SP2"),
    ("italy", "serie a", "I1"), ("italy", "serie b", "I2"),
    ("germany", "2 bundesliga", "D2"), ("germany", "bundesliga", "D1"),
    ("france", "ligue 1", "F1"), ("france", "ligue 2", "F2"),
    ("netherlands", "eredivisie", "N1"), ("belgium", "pro league", "B1"),
    ("portugal", "liga portugal", "P1"), ("portugal", "primeira liga", "P1"),
    ("turkiye", "super lig", "T1"), ("turkey", "super lig", "T1"),
    ("greece", "super league", "G1"),
    ("argentina", "liga profesional", "ARG"), ("austria", "bundesliga", "AUT"), ("brazil", "serie a", "BRA"),
    ("china", "super league", "CHN"), ("denmark", "superliga", "DNK"), ("finland", "veikkausliiga", "FIN"),
    ("ireland", "premier division", "IRL"), ("japan", "j1 league", "JPN"), ("mexico", "liga mx", "MEX"),
    ("norway", "eliteserien", "NOR"), ("poland", "ekstraklasa", "POL"), ("romania", "superliga", "ROU"),
    ("russia", "premier league", "RUS"), ("sweden", "allsvenskan", "SWE"), ("switzerland", "super league", "SWZ"),
    ("usa", "mls", "USA"), ("united states", "mls", "USA"),
]
_EXCLUDE_STAGE_WORDS = ("women", "feminine", "femenine", "frauen", "primavera", "youth", "u18", "u19", "u20", "u21", "u23", "friendly w", "reserve")


def is_excluded_stage(stage, h="", a=""):
    s = " " + base_name(stage) + " "
    for w in _EXCLUDE_STAGE_WORDS:
        if f" {w} " in s or (w in ("u18", "u19", "u20", "u21", "u23") and w in s.replace(" ", "")):
            return True
    for t in (h, a):
        if re.search(r"\bW$", (t or "").strip()) or re.search(r"\bWomen\b", t or "", re.I):
            return True
    return False


def comp_label(country, comp):
    c = (country or "").strip()
    comp = (comp or "").strip()
    if not c:
        return comp
    if c.lower() in comp.lower():
        return comp
    first = comp.split()[0] if comp else ""
    if first and difflib.SequenceMatcher(None, c.lower(), first.lower()).ratio() >= 0.6:
        return comp
    return f"{c} · {comp}" if comp else c


_BAD_STAGE_RE = re.compile(r"\b(u\d\d|ii|b|2|3|north|south|reserve|reserves|primavera|youth|women|feminine|femenine|femenina|femenino|frauen|friendly)\b")
_BAD_TEAM_RE = re.compile(r"\b(u\d\d|ii|b|jong|reserve|reserves|youth|primavera)\s*$", re.I)


def stage_hint(country, stage):
    c = base_name(country)
    s = base_name(stage)
    if is_excluded_stage(stage):
        return None
    if "cup" in s or "copa" in s or "coupe" in s or "beker" in s or "taca" in s or "pokal" in s or "coppa" in s:
        return None
    for cc, ss, code in _STAGE_PATTERNS:
        if (c == cc or c.startswith(cc)) and (s == ss or s.startswith(ss + " ") or (ss not in ("premier league", "championship", "league 1", "league 2", "national league", "super league", "superliga", "bundesliga", "serie a") and ss in s)):
            # avoid second divisions mapping onto first divisions
            if code in ("E0", "SC0", "SP1", "I1", "D1", "F1", "N1", "P1", "T1", "G1", "ARG", "AUT", "BRA", "CHN", "DNK", "IRL", "JPN", "MEX", "NOR", "POL", "ROU", "RUS", "SWE", "SWZ", "USA") and re.search(r"\b(2|ii|b)\b", s) and code not in ("D2",):
                continue
            return code
    return None


class Resolver:
    def __init__(self, league_data):
        self.by_lg = {}
        self.exact = {}
        self.all = []
        for code in LG_CODES:
            D = league_data[code]
            self.by_lg[code] = {}
            for t in D.teams:
                k = match_key(t)
                self.by_lg[code].setdefault(k, t)
                self.exact.setdefault(k, []).append((code, t))
                self.all.append((code, t, k))

    def resolve(self, name, hint=None):
        k = match_key(name)
        if not k:
            return None
        if hint and k in self.by_lg.get(hint, {}):
            return (hint, self.by_lg[hint][k])
        ex = self.exact.get(k, [])
        if len(ex) == 1:
            return ex[0]
        if len(ex) > 1:
            if hint:
                for e in ex:
                    if e[0] == hint:
                        return e
            return ex[0]
        pool = [(c, t, kk) for c, t, kk in self.all if (hint is None or c == hint)]
        if not pool:
            return None
        tk = set(k.split())
        best = None
        for c, t, kk in pool:
            tt = set(kk.split())
            if tk and tt and (tk <= tt or tt <= tk):
                score = len(tk & tt) / len(tk | tt)
                if best is None or score > best[0]:
                    best = (score, (c, t))
        if best and best[0] >= 0.5:
            return best[1]
        for c, t, kk in pool:
            r = difflib.SequenceMatcher(None, k, kk).ratio()
            if r >= 0.86 and (best is None or r > best[0]):
                best = (r, (c, t))
        if best:
            return best[1]
        return None


# ---------------------------------------------------------------- LiveScore daily feed

_LS_FIN = {"FT", "AET", "AP", "AWD", "WO"}
_LS_OFF = {"Postp.", "Canc.", "Abandoned", "Susp.", "TBD"}
_LS_HEADERS = {"Accept": "application/json", "Origin": "https://www.livescore.com", "Referer": "https://www.livescore.com/"}


def _ls_date(d):
    return d.strftime("%Y%m%d")


def fetch_livescore_day(day):
    key = _ls_date(day)
    dest = LS_DIR / f"{key}.json"
    is_past = day < SNAPSHOT_DT.date() - timedelta(days=1)
    cached = dest.exists() and dest.stat().st_size > 500 and is_past
    if not cached:
        data = fetch_bytes(f"https://prod-cdn-public-api.livescore.com/v1/api/app/date/soccer/{key}/0", headers=_LS_HEADERS)
        if data:
            try:
                json.loads(data)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            except Exception:
                pass
    if not dest.exists():
        return []
    try:
        j = json.loads(dest.read_text(encoding="utf-8"))
    except Exception:
        return []
    events = []
    for stage in j.get("Stages", []) or []:
        country = (stage.get("Cnm") or "").strip()
        comp = (stage.get("Snm") or "").strip()
        for e in stage.get("Events", []) or []:
            t1 = (e.get("T1") or [{}])[0]
            t2 = (e.get("T2") or [{}])[0]
            h, a = (t1.get("Nm") or "").strip(), (t2.get("Nm") or "").strip()
            if not h or not a:
                continue
            esd = str(e.get("Esd") or "")
            if len(esd) < 12:
                continue
            d = f"{esd[0:4]}-{esd[4:6]}-{esd[6:8]}"
            t = f"{esd[8:10]}:{esd[10:12]}"
            eps = str(e.get("Eps") or "").strip()
            tr1, tr2 = e.get("Tr1"), e.get("Tr2")
            hs = int(tr1) if tr1 not in (None, "") else None
            as_ = int(tr2) if tr2 not in (None, "") else None
            hs1, as1 = e.get("Trh1"), e.get("Trh2")
            hth = int(hs1) if hs1 not in (None, "") else None
            hta = int(as1) if as1 not in (None, "") else None
            minute = None
            if eps in _LS_FIN:
                st = "FT"
            elif eps in ("HT",):
                st = "HT"
            elif eps in _LS_OFF or eps.startswith("Postp") or eps.startswith("Canc"):
                st = "OFF"
            elif re.match(r"^\d+'", eps):
                st = "LIVE"
                mm = re.match(r"^(\d+)", eps)
                minute = int(mm.group(1)) if mm else None
            elif e.get("Epr") == 0 or eps in ("NS", "TBD", ""):
                st = "NS"
            elif hs is not None:
                st = "LIVE"
            else:
                st = "NS"
            events.append({
                "eid": str(e.get("Eid") or ""), "d": d, "t": t, "c": country, "comp": comp,
                "h": h, "a": a, "hs": hs, "as": as_, "hth": hth, "hta": hta,
                "st": st, "min": minute, "src": "livescore",
            })
    return events


# ---------------------------------------------------------------- news feeds

def _strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return " ".join(s.split())


def _rss_image(item):
    for child in item:
        tag = child.tag.lower()
        if tag.endswith("content") and child.attrib.get("url"):
            return child.attrib.get("url")
        if tag.endswith("thumbnail") and child.attrib.get("url"):
            return child.attrib.get("url")
        if tag.endswith("enclosure") and (child.attrib.get("type") or "").startswith("image"):
            return child.attrib.get("url")
    desc = item.findtext("description") or ""
    mm = re.search(r'<img[^>]+src="([^"]+)"', desc)
    return mm.group(1) if mm else None


def _parse_date(s):
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def load_news():
    items = []
    seen = set()
    for sid, name, url in NEWS_FEEDS:
        data = fetch_bytes(url, tries=2, headers={"Accept": "application/rss+xml, application/xml, text/xml"}, timeout=25)
        if not data:
            log(f"news feed failed: {name}")
            continue
        try:
            root = ET.fromstring(data)
        except Exception as e:
            log(f"news parse failed: {name}: {e}")
            continue
        got = 0
        for item in root.findall(".//item"):
            title = _strip_html(item.findtext("title") or "")
            link = (item.findtext("link") or "").strip()
            if not title or not link or link in seen:
                continue
            seen.add(link)
            pub = _parse_date(item.findtext("pubDate") or "")
            desc = _strip_html(item.findtext("description") or item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "")
            if len(desc) > 230:
                desc = desc[:227].rsplit(" ", 1)[0] + "…"
            items.append({
                "id": hashlib.sha1(link.encode()).hexdigest()[:10],
                "title": title[:180], "link": link, "src": sid, "source": name,
                "published": pub.strftime("%Y-%m-%dT%H:%M:%SZ") if pub else "",
                "ts": pub.timestamp() if pub else 0,
                "summary": desc,
                "img": _rss_image(item),
            })
            got += 1
            if got >= 12:
                break
        log(f"news: {name} -> {got} items")
    items.sort(key=lambda x: -x["ts"])
    for it in items:
        it.pop("ts", None)
    return items[:44]
