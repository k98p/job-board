"""Builds the rows for the Google Sheet and sends them: python3 -m jobboard.sheet"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .score import reason, score

IST = timezone(timedelta(hours=5, minutes=30))
VISA = {"not needed": "Not needed", "yes": "Sponsors", "unknown": "Not stated", "no": "No sponsorship"}


def when(iso):
    """IST time, or just the date for sites that don't publish a time."""
    if not iso:
        return ""
    if len(iso) == 10:
        return iso
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(IST).strftime("%Y-%m-%d %H:%M")


def rows(jobs, now):
    live = [(k, j) for k, j in jobs.items() if not j.get("closed")]
    out = [{"key": k, "score": score(j, now), "company": j["company"], "title": j["title"], "url": j["url"], "role": j["role"],
            "where": ", ".join(j["places"]), "experience": j["years"] or "Not stated", "visa": VISA[j["visa"]],
            "posted": when(j["posted"]), "found": when(j["first_seen"]), "why": reason(j, now)} for k, j in live]
    return sorted(out, key=lambda r: (-r["score"], r["company"], r["title"], r["key"]))


def main():
    url, key = os.environ.get("SHEET_URL"), os.environ.get("SHEET_KEY")
    if not url or not key:
        print("Google Sheet not connected yet: add the SHEET_URL and SHEET_KEY secrets")
        return 0
    data = json.loads((Path(__file__).resolve().parent.parent / "sheet.json").read_text())
    body = json.dumps({"key": key, "rows": data}).encode()
    err = None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=90) as r:
                reply = json.loads(r.read())
            if reply.get("ok"):
                print(f"sheet updated: {reply['open']} open jobs")
                return 0
            err = reply.get("error")
            break  # the script answered and refused: trying again won't help
        except Exception as e:
            err = type(e).__name__  # not the message: it could contain the URL
            time.sleep(5 * (i + 1))
    print("sheet update failed:", err)
    return 1


if __name__ == "__main__":
    sys.exit(main())
