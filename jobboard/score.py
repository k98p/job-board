"""Scores a job out of 100 and says why. Safe to tune: no job needs re-reading."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .match import REGION

STRONG = 85  # score that triggers an alert

DATA = Path(__file__).resolve().parent.parent / "data"
_norm = lambda n: re.sub(r"[^a-z0-9]", "", n.lower())
ALIAS = {"towerresearch": "towerresearchcapital", "imctrading": "imc", "graviton": "gravitonresearchcapital", "alphagrep": "alphagrepsecurities",
         "squarepoint": "squarepointcapital", "grafanalabs": "grafana", "decagon": "decagonai", "virtu": "virtufinancial", "togetherai": "together",
         "walmartglobaltech": "walmart", "figure": "figureai", "meta": "meta", "metaplatform": "meta", "bookingholdings": "bookingcom", "groklabs": "xai"}


def key(name):
    return ALIAS.get(_norm(name), _norm(name))


def _load_pay():
    """company -> {region: (position, rank, USD, where)}, using the most telling list each company is on."""
    best = {}
    for l in json.loads((DATA / "pay.json").read_text())["lists"]:
        usd_region = l["region"] in ("India", "US")  # one labour market, so dollars compare; elsewhere rank within the country does
        for rank, (name, usd) in enumerate(l["rows"], 1):
            order = (l["level"] != "all", -usd if usd_region and l["level"] == "all" else rank, rank)
            if l["country"] and l["level"] == "all":
                order = (False, *order[1:])
            where = l["place"] + ("" if l["level"] == "all" else f", {l['level']} level")
            got = best.setdefault(l["region"], {})
            # a country-wide list beats a city list for the same company
            pref = (l["level"] != "all", not l["country"], order)
            if key(name) not in got or pref < got[key(name)][0]:
                got[key(name)] = (pref, order, rank, usd, where, name)
    pay = {}
    for region, got in best.items():
        for pos, (k, v) in enumerate(sorted(got.items(), key=lambda kv: (kv[1][1], kv[0])), 1):
            pay.setdefault(k, {})[region] = (pos, v[2], v[3], v[4])
            NAMES.setdefault(k, v[5])
    return pay


NAMES = {}
PAY = _load_pay()
_wl = json.loads((DATA / "worklife.json").read_text())
WORKLIFE = {key(n): band for band in ("good", "mixed", "demanding") for n in _wl[band]}
LIFE_PTS = {"good": 10, "mixed": 6, "demanding": 2, "unknown": 5}

ROLE = {"Backend": 25, "Forward deployed": 25, "Software engineer": 22, "Full stack": 16}
PLACE = {"Bengaluru": 20, "Hyderabad": 20, "Remote (India)": 20, "Anywhere": 20, "India": 17, "London": 17, "Amsterdam": 17, "Zurich": 17, "Singapore": 16,
         "Melbourne": 15, "Dublin": 15, "Sydney": 14, "Remote (Europe)": 10, "Remote (SE Asia & Australia)": 12, "Remote (country not stated)": 7, "US": 3}
OTHER_PLACE = 13
VISA = {"not needed": (10, "no visa needed"), "yes": (10, "mentions visa sponsorship"), "unknown": (5, "sponsorship not stated"), "no": (-10, "no sponsorship")}
FRESH = [(1.5, 10), (3, 8), (7, 6), (14, 4), (30, 2)]  # (days since posting, points)
SPECIALIST = re.compile(r"machine learning|\bml\b|\bdata\b|security", re.I)


def age_days(iso, now=None):
    if not iso:
        return None
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return max(0.0, ((now or datetime.now(timezone.utc)) - d).total_seconds() / 86400)


def pay(name, regs=()):
    """(points, reason) from the pay lists: most if it ranks high in this job's region."""
    p = PAY.get(key(name), {})
    here = [p[r] for r in regs if r in p]
    if here:
        pos, rank, _, where = min(here)
        return 20 if pos <= 60 else 18 if pos <= 150 else 16, f"#{rank} for pay in {where}"
    if p:
        _, rank, _, where = min(p.values())
        return 14, f"#{rank} for pay in {where}"
    return None


def life(name):
    return WORKLIFE.get(key(name), "unknown")


def explain(j, now=None):
    """[(points, reason), ...] for one job."""
    pts = lambda p: PLACE.get(p, OTHER_PLACE)
    place = max(j["places"], key=pts)
    band = life(j["company"])
    age = age_days(j.get("posted") or j["first_seen"], now)
    y = j["years_min"]
    parts = [pay(j["company"], {REGION[p] for p in j["places"]}) or ({1: 12, 2: 8}.get(j["tier"], 5), "not in the pay lists"),
             (LIFE_PTS[band], f"work-life balance {band}"), (ROLE[j["role"]], j["role"].lower() + " role"), (pts(place), place), VISA[j["visa"]],
             (next((p for d, p in FRESH if age <= d), 0), ("posted" if j.get("posted") else "found") + (" today" if age < 1 else f" {int(age)} day{'s' * (int(age) != 1)} ago")),
             (2, "experience not stated") if y is None else (5, f"asks {j['years']} years, a good fit") if y >= 3 else (1, f"asks {j['years']} years, may be junior")]
    if SPECIALIST.search(j["title"]):
        parts.append((-5, "ML, data or security focus"))
    return parts


def score(j, now=None):
    return sum(p for p, _ in explain(j, now))


def reason(j, now=None):
    return "; ".join(f"{why} ({p:+d})" for p, why in explain(j, now))
