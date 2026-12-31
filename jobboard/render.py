"""Writes the status page (README.md) and the alert text."""
from datetime import datetime, timedelta, timezone

from .score import STRONG, age_days, score

IST = timezone(timedelta(hours=5, minutes=30))


def _cell(s):
    return str(s).replace("|", "/").replace("[", "(").replace("]", ")").replace("<", "&lt;").replace("\n", " ")


def group(jobs, now):
    """Same company and title is one row, however many offices or reposts it has."""
    g = {}
    for j in sorted(jobs, key=lambda j: -score(j, now)):
        g.setdefault((j["company"], j["title"].lower()), []).append(j)
    return list(g.values())


def _age(j, now):
    a = age_days(j.get("posted") or j["first_seen"], now)
    return "today" if a < 1.5 else f"{int(a)}d" if a <= 30 else "30d+"


def table(groups, now, limit):
    out = ["| Score | Company | Job | Where | Experience | Visa | Posted |", "|--:|---|---|---|---|---|---|"]
    for g in groups[:limit]:
        j = g[0]
        where = list(dict.fromkeys(p for x in g for p in x["places"]))
        more = "".join(f" [{n}]({x['url']})" for n, x in enumerate(g[1:4], 2))
        visa = {"not needed": "–", "yes": "sponsors", "no": "**no sponsorship**", "unknown": "not stated"}[j["visa"]]
        out.append(f"| {score(j, now)} | {_cell(j['company'])} | [{_cell(j['title'])}]({j['url']}){more} | {', '.join(where)} | {j['years'] or 'not stated'} | {visa} | {_age(j, now)} |")
    if len(groups) > limit:
        out.append(f"\n*{len(groups) - limit} more in `data/jobs.json`.*")
    return "\n".join(out)


def is_new(j, now):
    """First seen in the last day, and really recent (not an old job from a company just added)."""
    return age_days(j["first_seen"], now) < 1 and age_days(j.get("posted") or j["first_seen"], now) <= 7


def summary(jobs, status, now, waiting):
    """README.md: health only. The jobs themselves live in the Google Sheet."""
    live = [j for j in jobs.values() if not j.get("closed")]
    bad = sorted((v["name"], v["error"]) for v in status.values() if v["error"])
    out = ["# Job board", "", f"Last checked {now.astimezone(IST):%d %b %Y, %H:%M} IST. {len(live)} open jobs from {len(status)} companies, "
           f"{sum(is_new(j, now) for j in live)} new in the last 24 hours. The jobs are in the Google Sheet.", ""]
    if waiting:
        out += [f"{waiting} jobs are waiting to be read in the next runs.", ""]
    out += ["## Sources with problems", ""] + ([f"- {n}: {e}" for n, e in bad] or ["None."])
    out += ["", "## Changing it", "", "- Hourly steps: `RUNBOOK.md`", "- Companies: `companies.json`", "- Roles, places, experience: `jobboard/match.py`", "- Scoring: `jobboard/score.py`, pay data `data/pay.json`, work-life estimates `data/worklife.json`", ""]
    return "\n".join(out)


def alert(fresh, now):
    strong = [g for g in group([j for j in fresh if is_new(j, now)], now) if score(g[0], now) >= STRONG]
    return (table(strong, now, 30) + "\n") if strong else ""
