"""Writes the board (README.md) and the alert text."""
from datetime import datetime, timedelta, timezone

from .match import HOME, STRONG, age_days, score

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


def section(groups, now, limit, per_company=10):
    """Best rows on top, with the overflow folded so one big company can't fill the page."""
    top, rest, n = [], [], {}
    for g in groups:
        c = g[0]["company"]
        n[c] = n.get(c, 0) + 1
        (top if n[c] <= per_company and len(top) < limit else rest).append(g)
    out = table(top, now, limit)
    if rest:
        out += f"\n\n<details><summary>{len(rest)} more</summary>\n\n{table(rest, now, 250)}\n\n</details>"
    return out


def board(jobs, status, now, waiting):
    live = [j for j in jobs.values() if not j.get("closed")]
    groups = group(live, now)
    new = [g for g in groups if any(is_new(j, now) for j in g)]
    bad = {k: v for k, v in status.items() if v["error"]}
    sec = lambda test: [g for g in groups if test({p for j in g for p in j["places"]})]
    out = ["# Job board", "",
           f"**{len(groups)} open matches**, {len(new)} new in the last 24 hours. Last checked {now.astimezone(IST):%d %b %Y, %H:%M} IST.", "",
           "Backend, software engineer and forward deployed roles that suit about 5.5 years' experience. Best matches first; a number after a title links to another posting of the same job.", ""]
    if bad:
        out += [f"> **{len(bad)} of {len(status)} sources failed this run:** {', '.join(sorted(v['name'] for v in bad.values()))}. Their earlier jobs are kept.", ""]
    if waiting:
        out += [f"> {waiting} more jobs are waiting for their descriptions to be read in the next runs.", ""]
    out += ["## New in the last 24 hours", "", section(new, now, 60) if new else "Nothing new.", ""]
    used = lambda s: bool(s & HOME)
    for name, test, limit, fold in [
        ("Bengaluru, Hyderabad and remote in India", used, 100, False),
        ("London, Amsterdam and Zurich", lambda s: not used(s) and s & {"London", "Amsterdam", "Zurich"}, 80, False),
        ("Singapore and Australia", lambda s: not used(s) and not s & {"London", "Amsterdam", "Zurich"} and s & {"Singapore", "Melbourne", "Sydney"}, 60, False),
        ("Dublin, Berlin and Munich", lambda s: not used(s) and not s & {"London", "Amsterdam", "Zurich", "Singapore", "Melbourne", "Sydney"} and s & {"Dublin", "Berlin", "Munich"}, 60, False),
        ("Remote elsewhere", lambda s: s <= {"Remote", "Remote (country not stated)", "US"} and s != {"US"}, 50, True),
        ("US, sponsorship mentioned", lambda s: s == {"US"}, 50, True)]:
        gs = sec(test)
        body = section(gs, now, limit) if gs else "No matches right now."
        out += ([f"<details><summary><b>{name} ({len(gs)})</b></summary>", "", body, "", "</details>", ""] if fold else [f"## {name} ({len(gs)})", "", body, ""])
    out += ["<details><summary><b>Sources</b></summary>", "", "| Source | Jobs read | Last worked | Problem |", "|---|--:|---|---|"]
    for v in sorted(status.values(), key=lambda v: (not v["error"], v["name"])):
        ok = datetime.fromisoformat(v["last_ok"]).astimezone(IST).strftime("%d %b %H:%M") if v["last_ok"] else "never"
        out.append(f"| {_cell(v['name'])} | {v['count']} | {ok} | {_cell(v['error'] or '')} |")
    out += ["", "</details>", "", "To add a company, edit `companies.json`. To change roles, places or experience, edit `jobboard/match.py`.", ""]
    return "\n".join(out)


def alert(fresh, now):
    strong = [g for g in group([j for j in fresh if is_new(j, now)], now) if score(g[0], now) >= STRONG]
    return (table(strong, now, 30) + "\n") if strong else ""
