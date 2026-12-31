"""Builds the spreadsheet: one tab per region plus the company ranking.
python3 -m jobboard.sheet out.xlsx writes it as an Excel file (Google Sheets opens it too)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .match import REGIONS, regions
from .score import NAMES, PAY, key, life, reason, score

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
VISA = {"not needed": "Not needed", "yes": "Sponsors", "unknown": "Not stated", "no": "No sponsorship"}
HEAD = ["Score", "Company", "Job", "Link", "Role", "Where", "Experience", "Visa", "Posted (IST)", "Found (IST)", "Why this score", "Status", "Notes", "ID"]
CO_HEAD = ["Region", "Rank", "Company", "Median pay (USD)", "Pay rank", "Pay list used", "Work-life balance (estimate)", "Read automatically?", "Open matches in region", "What to do"]
TOP = 250  # companies per region
LIFE_SHIFT = {"good": -25, "demanding": 25}  # places gained or lost in the ranking
SKIP = {key(n) for n in ["p0", "X-Team", "Casa Tarradellas", "NSW Department of Education", "Magic Leap", "VeChain", "Hopin", "MilkRun", "Peoplebank",
                         "Qarik", "Clubhouse", "Tata Consultancy Services", "Mayhem Studios"]}
NOTES = ["Pay: Levels.fyi, median total yearly pay for software engineers, read 31 Dec 2026. 'Pay list used' shows the country, city or level the figure is for.",
         "India and US are ordered by pay. Europe and SE Asia & Australia are ordered by pay rank within each country, because pay levels differ between countries.",
         "Work-life balance is Claude's estimate from general reputation, not survey data. Good moves a company up 25 places, demanding down 25. Edit data/worklife.json to correct it.",
         "'No pay data' marks employers that hire in the region but are not on any pay list. They are only used to fill the list to 250."]


def when(iso):
    """IST time, or just the date for sites that don't publish a time."""
    if not iso:
        return ""
    if len(iso) == 10:
        return iso
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(IST).strftime("%Y-%m-%d %H:%M")


def spread(rows):
    """Best first, but each further job from one company drops 2 points in the order, so big employers can't fill the top."""
    seen, out = {}, []
    for r in sorted(rows, key=lambda r: (-r[0], r[1], r[2], r[-1])):
        n = seen[r[1]] = seen.get(r[1], -1) + 1
        out.append((-(r[0] - 2 * n), r[1], r[2], r[-1], r))
    return [x[-1] for x in sorted(out, key=lambda x: x[:4])]


def companies(jobs, status, region):
    """The region's top 250 by pay, moved up or down by the work-life estimate."""
    read, hires = {}, set()
    for v in status.values():
        if v["last_ok"]:
            read[key(v["name"])] = v["name"]
            if region in v.get("regions", []):
                hires.add(key(v["name"]))
    count = {}
    for j in jobs.values():
        if not j.get("closed") and region in regions(j["places"]):
            count[key(j["company"])] = count.get(key(j["company"]), 0) + 1
    pool = sorted((p[region][0] + LIFE_SHIFT.get(life(NAMES[k]), 0), p[region][0], k) for k, p in PAY.items() if region in p and k not in SKIP)
    ranked = [k for _, _, k in pool]
    ranked += sorted((k for k in hires if region not in PAY.get(k, {})), key=lambda k: (life(read[k]) == "demanding", -count.get(k, 0), k))
    out = []
    for i, k in enumerate(ranked[:TOP], 1):
        _, rank, usd, where = PAY.get(k, {}).get(region, (0, "", "No pay data", ""))
        name = NAMES.get(k) or read[k]
        out.append([region, i, name, usd, rank, where, life(name).capitalize(), "Yes" if k in read else "No", count.get(k, 0), "" if k in read else "Set a LinkedIn job alert"])
    return out


COMPANY_TABS = {"India": "Top 250 India", "SE Asia & Australia": "Top 250 SE Asia & Aus", "Europe": "Top 250 Europe", "US": "Top 250 US"}


def tabs(jobs, status, now):
    by = {r: [] for r in REGIONS}
    for k, j in jobs.items():
        if j.get("closed"):
            continue
        row = [score(j, now), j["company"], j["title"], j["url"], j["role"], ", ".join(j["places"]), j["years"] or "Not stated", VISA[j["visa"]],
               when(j["posted"]) or when(j["first_seen"])[:10] + " (found)", when(j["first_seen"]), reason(j, now), "", "", k]
        for r in regions(j["places"]):
            by[r].append(row)
    return {**{r: [HEAD] + spread(rows) for r, rows in by.items()}, **{t: [CO_HEAD] + companies(jobs, status, r) for r, t in COMPANY_TABS.items()}}


def main(out):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    wb.remove(wb.active)
    font, blue = Font(name="Arial", size=10), Font(name="Arial", size=10, color="0563C1", underline="single")
    bold, fill = Font(name="Arial", size=10, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
    plain, wrap = Alignment(vertical="top"), Alignment(vertical="top", wrap_text=True)
    for name, rows in json.loads((ROOT / "sheet.json").read_text()).items():
        ws = wb.create_sheet(name)
        jobs = rows[0] == HEAD
        for r, row in enumerate(rows, 1):
            for c, v in enumerate(row, 1):
                cell = ws.cell(r, c, v if v != "" else None)
                if isinstance(v, str) and v:
                    cell.data_type = "s"  # never treat job text as a formula
                cell.font, cell.alignment = (bold if r == 1 else font), (wrap if r == 1 or jobs and c in (3, 6, 11) else plain)
                if r == 1:
                    cell.fill = fill
            if jobs and r > 1:
                link = ws.cell(r, 4)
                link.value, link.hyperlink, link.font = "Open", row[3], blue
            if not jobs and r > 1:
                ws.cell(r, 4).number_format = "$#,##0"
        for c, w in enumerate([7, 20, 46, 8, 17, 22, 12, 15, 17, 17, 70, 12, 24, 14] if jobs else [20, 7, 32, 16, 10, 24, 18, 18, 16, 26], 1):
            ws.column_dimensions[get_column_letter(c)].width = w
        ws.freeze_panes = "D2" if jobs else "A2"
        ws.auto_filter.ref = ws.dimensions
        if jobs:
            ws.column_dimensions["N"].hidden = True
            dv = DataValidation(type="list", formula1='"To apply,Applied,Interview,Offer,Rejected,Skip"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"L2:L{len(rows) + 500}")
        else:
            for i, t in enumerate(NOTES):
                ws.cell(len(rows) + 2 + i, 1, t).font = Font(name="Arial", size=9, italic=True)
    wb.save(out)


if __name__ == "__main__":
    main(sys.argv[1])
