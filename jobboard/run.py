"""One hourly run: read every source, judge new jobs, update data/ and README.md."""
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import match, render, sheet, sources
from .score import age_days

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MISSES = 2          # runs a job must be missing before we call it closed
UNSEEN_DAYS = 2     # the same, for sites we only read in part each run
KEEP_CLOSED = 30    # days


def load(name):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else {}


def save(name, d):
    (DATA / name).write_text(json.dumps(d, indent=0, sort_keys=True, ensure_ascii=False) + "\n")


BUSY = "busy"       # the site asked us to slow down; try again next hour
STALE_HOURS = 8     # only report a busy site as a problem after this long


def read_all(srcs, status):
    """Every source at once, except Workday: its companies share one limit, so read
    them one by one, longest-waiting first, and stop after eight refusals."""
    wd = sorted((s for s in srcs if s[0] == "workday"), key=lambda s: status.get(f"workday:{s[1]}", {}).get("last_ok") or "")

    def workday():
        out, refused = [], 0
        for s in wd:
            r = (s, [], BUSY, False) if refused >= 8 else read(s)
            if r[2] == BUSY:
                refused += 1
                time.sleep(2)
            out.append(r)
        return out

    with ThreadPoolExecutor(32) as pool:
        slow = pool.submit(workday)
        yield from pool.map(read, [s for s in srcs if s[0] != "workday"])
        yield from slow.result()


def read(src):
    system, board, _, _ = src
    try:
        return src, sources.lister(system, board)(board), None, False
    except sources.Partial as e:
        return src, e.jobs, e.why, True
    except sources.OutOfTime:
        return src, [], BUSY, False
    except Exception as e:  # one broken site must never stop the others
        return src, [], BUSY if getattr(e, "code", 0) == 429 else f"{type(e).__name__}: {e}"[:120], False


def really_gone(j, k, stamp):
    """Microsoft only lets us read a few jobs at a time, so unseen doesn't mean closed: open the job itself."""
    try:
        sources.microsoft_detail("", {"id": k.rsplit(":", 1)[-1]})
        j["last_seen"] = stamp
        return False
    except Exception as e:
        return getattr(e, "code", 0) == 404


def main():
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    budget = float(os.environ.get("DETAIL_SECONDS", 50))
    rules = hashlib.sha256((ROOT / "jobboard/match.py").read_bytes()).hexdigest()[:12]
    jobs, seen, status = load("jobs.json"), load("seen.json"), load("status.json")
    if seen.get("_rules") != rules:   # filters changed: look at everything again
        seen = {"_rules": rules}
    recheck = {k for k, j in jobs.items() if j.get("rules") != rules}

    cfg = json.loads((ROOT / "companies.json").read_text())
    todo_src = [(s, b, n, t) for s, bs in cfg.items() if isinstance(bs, dict) for b, (n, t) in bs.items()]
    sources.deadline = time.monotonic() + float(os.environ.get("LIST_SECONDS", 45))
    present, queue, ok, part = set(), [], set(), set()
    for (system, board, name, tier), found, err, partial in read_all(todo_src, status):
        key = f"{system}:{board}"
        old = status.get(key, {})
        if not err and not found and not partial and old.get("count", 0) >= 10:
            err = "returned no jobs, but had some before"
        problem = err
        if err == BUSY:
            waited = age_days(old.get("last_ok"), now)
            problem = None if waited is not None and waited * 24 < STALE_HOURS else "too busy to read, will keep trying"
        status[key] = {"name": name, "count": old.get("count", 0) if err else len(found), "error": problem, "last_ok": old.get("last_ok") if err else stamp, "regions": old.get("regions", [])}
        if err:
            continue
        ok.add(key)
        if partial:
            part.add(key)
        if found:
            hires = {r for j in found for r in match.regions(match.places(j["locations"], j["remote"]))}
            status[key]["regions"] = sorted(hires | (set(old.get("regions", [])) if partial else set()))
        for j in found:
            k = f"{key}:{j['id']}"
            if k in present or not match.role(j["title"]):
                continue
            where = match.places(j["locations"], j["remote"])
            if not where and not j.get("unknown_place"):
                continue
            present.add(k)
            if k in jobs and k not in recheck:
                jobs[k].update(misses=0, url=j["url"])
                jobs[k].pop("closed", None)
                if partial:
                    jobs[k]["last_seen"] = stamp
            elif k in seen:
                seen[k][1] = stamp[:10]
            else:
                queue.append((where == ["US"], tier, k, system, board, name, j))
    status = {k: v for k, v in status.items() if k in {f"{s}:{b}" for s, b, _, _ in todo_src}}

    # Read descriptions for jobs we haven't judged. US jobs go last.
    queue.sort(key=lambda q: q[:3])
    sources.deadline = time.monotonic() + budget
    fresh, failed, waiting = [], 0, 0

    def judge(q):
        _, tier, k, system, board, name, j = q
        desc = j["desc"]
        if desc is None:
            try:
                desc, locs = sources.detailer(system, board)(board, j)
                if locs:
                    j["locations"] = [l for l in locs if l]
            except sources.OutOfTime:
                return q, "wait", None
            except Exception as e:
                return q, "fail", f"{type(e).__name__}: {e}"[:120]
        return q, *match.judge(j, match.text(desc))

    # Each site gets its own workers, so a slow one can't hold up the rest.
    sites = {}
    for q in queue:
        sites.setdefault(q[4] if q[3] == "direct" or q[3] == "workday" else q[3], []).append(q)

    def site(qs):
        with ThreadPoolExecutor(10) as p:
            return list(p.map(judge, qs))

    with ThreadPoolExecutor(max(1, len(sites))) as pool:
        for q, good, why in (r for rs in pool.map(site, sites.values()) for r in rs):
            _, tier, k, system, board, name, j = q
            if good == "wait":
                waiting += 1
            elif good == "fail":
                failed += 1
                print("detail failed", k, why, file=sys.stderr)
            elif good is None:
                seen[k] = [why, stamp[:10]]
                jobs.pop(k, None)
            else:
                new = k not in jobs
                jobs[k] = {"company": name, "tier": tier, "title": j["title"], "url": j["url"], "posted": j["posted"], "rules": rules, "misses": 0,
                           "first_seen": stamp if new else jobs[k]["first_seen"], **good}
                if new:
                    fresh.append(jobs[k])
                if f"{system}:{board}" in part:
                    jobs[k]["last_seen"] = stamp

    for k in list(jobs):
        key = k.rsplit(":", 1)[0]
        j = jobs[k]
        if key not in status:
            del jobs[k]                       # company removed from the list
        elif k not in present and key in ok:
            if key in part and key != "direct:microsoft":
                continue                      # cut off midway, so missing proves nothing
            if key in part:
                gone = age_days(j.get("last_seen", j["first_seen"]), now) > UNSEEN_DAYS and not j.get("closed") and really_gone(j, k, stamp)
            else:
                j["misses"] = j.get("misses", 0) + 1
                gone = j["misses"] >= MISSES
            if gone:
                j.setdefault("closed", stamp)
        if k in jobs and j.get("closed") and age_days(j["closed"], now) > KEEP_CLOSED:
            del jobs[k]
    seen = {k: v for k, v in seen.items() if k == "_rules" or age_days(v[1], now) <= KEEP_CLOSED}

    DATA.mkdir(exist_ok=True)
    save("jobs.json", jobs), save("seen.json", seen), save("status.json", status)
    (ROOT / "README.md").write_text(render.summary(jobs, status, now, waiting))
    (ROOT / "alert.md").write_text(render.alert(fresh, now))
    (ROOT / "sheet.json").write_text(json.dumps(sheet.tabs(jobs, status, now), ensure_ascii=False))
    bad = [v["name"] + ": " + v["error"] for v in status.values() if v["error"]]
    print(f"sources {len(ok)}/{len(status)} ok, judged {len(queue) - waiting - failed}, new {len(fresh)}, waiting {waiting}, detail failures {failed}, "
          f"open {sum(not j.get('closed') for j in jobs.values())}")
    print("\n".join("FAILED " + b for b in bad))
    return 1 if len(bad) > len(status) / 2 else 0


if __name__ == "__main__":
    sys.exit(main())
