"""Works out the few changes the Google Sheet needs since the last hour.

python3 -m jobboard.sync        prints the requests to send (one JSON array per line, nothing if no change)
python3 -m jobboard.sync done   records them as sent; run it only after every line was accepted

Only new rows are added and closed jobs marked, so Status and Notes are never touched."""
import json
import re
import sys
from pathlib import Path

from .match import REGIONS

ROOT = Path(__file__).resolve().parent.parent
STATE, PENDING = ROOT / "data/sheet_state.json", ROOT / "sheet_pending.json"
MAX_ROWS = 40      # new rows per run; the rest wait for the next hour
PER_CALL = 20
WIDTH, POSTED, ID = 14, 8, 13


def cell(v):
    if isinstance(v, (int, float)):
        return {"userEnteredValue": {"numberValue": v}}
    return {"userEnteredValue": {"stringValue": v}} if v else {}


def plan(tabs, state):
    """(list of request batches, new state)"""
    ids, new_ids, batches, left = state["tabs"], {}, [], MAX_ROWS
    for tab in REGIONS:
        rows = {r[ID]: r for r in tabs[tab][1:]}
        have = set(ids[tab])
        add = sorted((r for k, r in rows.items() if k not in have), key=lambda r: (r[POSTED], r[0]), reverse=True)[:left]
        left -= len(add)
        gone = sorted(have - set(rows))
        sid, reqs = state["sheet_ids"][tab], []
        for i in range(0, len(gone), 25):
            find = "^(" + "|".join(re.escape(k).replace("\\-", "-").replace("\\ ", " ") for k in gone[i:i + 25]) + ")$"
            reqs.append({"findReplace": {"find": find, "replacement": "closed $1", "searchByRegex": True, "matchCase": True, "range": {
                "sheetId": sid, "startRowIndex": 1, "startColumnIndex": ID, "endColumnIndex": WIDTH}}})
        for i in range(0, len(add), PER_CALL):
            part = add[i:i + PER_CALL]
            r = reqs if i == 0 else []
            r.append({"insertDimension": {"range": {"sheetId": sid, "dimension": "ROWS", "startIndex": 1, "endIndex": 1 + len(part)}, "inheritFromBefore": False}})
            r.append({"updateCells": {"start": {"sheetId": sid, "rowIndex": 1, "columnIndex": 0}, "fields": "userEnteredValue",
                                      "rows": [{"values": [cell(v) for v in x]} for x in part]}})
            if r is not reqs:
                batches.append(r)
        if add:
            reqs.append({"sortRange": {"range": {"sheetId": sid, "startRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": WIDTH},
                                       "sortSpecs": [{"dimensionIndex": POSTED, "sortOrder": "DESCENDING"}]}})
        if reqs:
            batches.append(reqs)
        new_ids[tab] = sorted((have - set(gone)) | {r[ID] for r in add})
    return batches, {**state, "tabs": new_ids}


def main():
    if sys.argv[1:] == ["done"]:
        STATE.write_text(PENDING.read_text())
        PENDING.unlink()
        print("recorded")
        return
    batches, new = plan(json.loads((ROOT / "sheet.json").read_text()), json.loads(STATE.read_text()))
    PENDING.write_text(json.dumps(new, indent=0, ensure_ascii=False) + "\n")
    for b in batches:
        print(json.dumps(b, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
