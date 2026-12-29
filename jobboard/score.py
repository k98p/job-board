"""Scores a job out of 100 and says why. Safe to tune: no job needs re-reading."""
import re
from datetime import datetime, timezone

STRONG = 85  # score that triggers an alert

COMPANY = {1: (30, "top-target company"), 2: (22, "strong company"), 3: (14, "lower-priority company")}
ROLE = {"Backend": 25, "Forward deployed": 25, "Software engineer": 22, "Full stack": 16}
PLACE = {"Bengaluru": 20, "Hyderabad": 20, "Remote (India)": 19, "India": 17, "London": 17, "Amsterdam": 17, "Zurich": 17, "Singapore": 16,
         "Melbourne": 15, "Dublin": 15, "Sydney": 14, "Berlin": 14, "Munich": 14, "Remote": 13, "Remote (country not stated)": 7, "US": 3}
VISA = {"not needed": (10, "no visa needed"), "yes": (10, "mentions visa sponsorship"), "unknown": (5, "sponsorship not stated"), "no": (-10, "no sponsorship")}
FRESH = [(1.5, 10), (3, 8), (7, 6), (14, 4), (30, 2)]  # (days since posting, points)
SPECIALIST = re.compile(r"machine learning|\bml\b|\bdata\b|security", re.I)


def age_days(iso, now=None):
    if not iso:
        return None
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return max(0.0, ((now or datetime.now(timezone.utc)) - d).total_seconds() / 86400)


def explain(j, now=None):
    """[(points, reason), ...] for one job."""
    place = max(j["places"], key=PLACE.get)
    age = age_days(j.get("posted") or j["first_seen"], now)
    y = j["years_min"]
    parts = [COMPANY[j["tier"]], (ROLE[j["role"]], j["role"].lower() + " role"), (PLACE[place], place), VISA[j["visa"]],
             (next((p for d, p in FRESH if age <= d), 0), "posted today" if age < 1 else f"posted {int(age)} day{'s' * (int(age) != 1)} ago"),
             (2, "experience not stated") if y is None else (5, f"asks {j['years']} years, a good fit") if y >= 3 else (1, f"asks {j['years']} years, may be junior")]
    if SPECIALIST.search(j["title"]):
        parts.append((-5, "ML, data or security focus"))
    return parts


def score(j, now=None):
    return sum(p for p, _ in explain(j, now))


def reason(j, now=None):
    return "; ".join(f"{why} ({p:+d})" for p, why in explain(j, now))
