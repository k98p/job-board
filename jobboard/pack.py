"""Application packs: a tailored resume PDF and a page of ready answers for one job.

python3 -m jobboard.pack start "<job ID>"   gathers the job, its form questions and the standard answers
python3 -m jobboard.pack review             writes the master resume and standard answers as a page to check
python3 -m jobboard.pack build <folder>     checks packs/<folder>/tailored.json, then writes resume.pdf and answers.html

Claude writes tailored.json between the two steps (see RUNBOOK.md). The build refuses any number or
technology that isn't in profile/master.json, so a resume can't claim something the person didn't do."""
import hashlib
import html
import json
import re
import sys
from pathlib import Path

from . import match, sources

ROOT = Path(__file__).resolve().parent.parent
PACKS = ROOT / "packs"
HOME = {"Bengaluru", "Hyderabad", "India", "Remote (India)"}


def load(p):
    return json.loads((ROOT / p).read_text())


# --- start ----------------------------------------------------------------
def standard(label, ans, in_india):
    """(answer, True if only the person can give it) for a common question, or None when it isn't a standard one."""
    l = label.lower()
    where = "india" if in_india else "elsewhere"
    if re.search(r"relative|family member|personal relationship|conflict of interest|outside (business|activit)|side business|(employed|worked|work) (by|at|for|with)\b.{0,60}(past|before|previously)|"
                 r"consent|acknowledg|agree|certify|confirm|privacy|gender|ethnic|\brace\b|veteran|disabilit|pronoun|date of birth|criminal|non-?compete", l):
        return None, True  # personal or legal: never answered for them
    for rx, k in [(r"^first name|given name", "first_name"), (r"^last name|surname|family name", "last_name"), (r"preferred (first )?name", "first_name"),
                  (r"^(full |legal )?name\b", "full_name"), (r"e-?mail", "email"), (r"phone|mobile", "phone"), (r"linkedin", "linkedin"), (r"github|portfolio|website", "github"),
                  (r"sponsor|visa", "sponsorship_" + where), (r"authori[sz]ed|right to work|eligible to work|legally|work permit", "authorised_" + where),
                  (r"notice period|when can you (start|join)|start date|availab\w+ to start", "notice_period"), (r"(current|present).{0,20}(salary|ctc|compensation)", "current_salary"),
                  (r"salary|ctc|compensation", "expected_salary_india" if in_india else "expected_salary_abroad"), (r"relocat", "relocate"),
                  (r"(in|from|at)[ -](the |our )?office|hybrid|on-?site", "work_from_office"), (r"hear about|how did you (find|hear)", "heard_about"),
                  (r"(previously|ever|before).{0,40}(work|employ|contract)", "previously_worked_there"),
                  (r"current (company|employer)", "current_company"), (r"current (title|role|position)", "current_title"),
                  (r"years of (relevant |professional |total )?experience", "years_experience"),
                  (r"(city|where|country|location).{0,40}(live|based|located|reside|current)|current (city|location)|^location", "current_city")]:
        if re.search(rx, l):
            return ans.get(k), ans.get(k) is None
    return None


def questions(key):
    system, board, n = key.split(":", 1)[0], key.split(":", 1)[1].rsplit(":", 1)[0], key.rsplit(":", 1)[-1]
    if system != "greenhouse":
        return None
    d = sources.fetch(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{n}?questions=true")
    out = []
    for q in (d.get("questions") or []) + (d.get("location_questions") or []):
        f = q["fields"][0]
        if f["type"] == "input_hidden" or re.search("resume|cover letter", q["label"], re.I) and f["type"] == "input_file":
            continue
        out.append({"question": match.text(q["label"]), "required": bool(q["required"]), "long": f["type"] == "textarea", "options": [v["label"] for v in f.get("values") or []][:30]})
    return out


def describe(key, job):
    system, rest = key.split(":", 1)
    board, n = rest.rsplit(":", 1)
    get = sources.detailer(system, board)
    if get:
        j = {"id": n, "url": job["url"]}
        if system == "workday":
            j["path"] = job["url"].split(".myworkdayjobs.com/", 1)[1].split("/", 1)[1]
            j["path"] = "/" + j["path"]
        return match.text(get(board, j)[0])
    for j in sources.lister(system, board)(board):
        if j["id"] == n:
            return match.text(j["desc"])
    raise LookupError("the job is no longer listed")


def start(key):
    job = load("data/jobs.json")[key]
    folder = re.sub(r"[^a-z0-9]+", "-", f"{job['company']} {job['title']}".lower()).strip("-")[:60] + "-" + re.sub(r"\W", "", key.rsplit(":", 1)[-1])[-6:]
    ans, in_india = load("profile/answers.json"), bool(set(job["places"]) & HOME)
    qs = questions(key)
    for q in qs or []:
        s = standard(q["question"], ans, in_india)
        if s:
            q["answer"], q["only_you"] = s
    d = {"id": key, "folder": folder, **{k: job[k] for k in ("company", "title", "url", "places", "visa", "years")}, "questions": qs, "description": describe(key, job)[:9000]}
    (PACKS / folder).mkdir(parents=True, exist_ok=True)
    (PACKS / folder / "job.json").write_text(json.dumps(d, indent=1, ensure_ascii=False))
    print(json.dumps(d, indent=1, ensure_ascii=False))


# --- checks ---------------------------------------------------------------
def _flat(x):
    if isinstance(x, dict):
        return " ".join(_flat(v) for k, v in x.items() if not k.startswith("_"))
    return " ".join(map(_flat, x)) if isinstance(x, list) else str(x)


_norm = lambda w: re.sub(r"[^a-z0-9+#]", "", w.lower())


def problems(t, master):
    """Everything in the tailored resume that the master resume doesn't support."""
    bullets = {b["id"]: b["text"] for e in master["experience"] for b in e["bullets"]} | {b["id"]: b["text"] for b in master["achievements"]}
    known = {_norm(w) for w in re.split(r"[\s/(),;:–-]+", _flat(master))}
    out = []
    chosen = [b for e in t["experience"] for b in e["bullets"]] + t.get("achievements", [])
    for b in chosen:
        if b["id"] not in bullets:
            out.append(f"bullet '{b['id']}' is not in the master resume")
            continue
        new, src = b.get("text", bullets[b["id"]]), bullets[b["id"]]
        for n in re.findall(r"\d[\d,.]*", new):
            if n.strip(".,") not in {x.strip(".,") for x in re.findall(r"\d[\d,.]*", src)}:
                out.append(f"bullet '{b['id']}': the number {n} is not in the original")
    for where, s in [("headline", t["headline"])] + [(b["id"], b.get("text", "")) for b in chosen]:
        for m in re.finditer(r"(?<![.!?] )(?<!^)\b[A-Z][\w+#.]*|\b\w*[a-z][A-Z]\w*", s):
            w = m[0].strip(".")
            if _norm(w) not in known:
                out.append(f"'{where}' mentions {w}, which is not in the master resume")
    have = {s for g in master["skills"].values() for s in g}
    out += [f"skill '{s}' is not in the master resume" for g in t["skills"].values() for s in g if s not in have]
    jobs = {(e["company"], e["title"], e["dates"]) for e in master["experience"]}
    out += [f"job '{e['title']}, {e['dates']}' doesn't match the master resume" for e in t["experience"] if (e["company"], e["title"], e["dates"]) not in jobs]
    if [e["dates"] for e in t["experience"] if e["company"] == "Deutsche Bank"] != [e["dates"] for e in master["experience"] if e["company"] == "Deutsche Bank"]:
        out.append("both Deutsche Bank roles must stay on the resume, in order")
    return out


# --- build ----------------------------------------------------------------
def pdf(t, master, path):
    """One page if it fits at a readable size. Returns the page count."""
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Table, TableStyle
    e = lambda s: html.escape(s, quote=False)
    bullets = {b["id"]: b["text"] for x in master["experience"] for b in x["bullets"]} | {b["id"]: b["text"] for b in master["achievements"]}
    for size in (10.3, 10, 9.7, 9.4, 9.1, 8.8):
        base = ParagraphStyle("b", fontName="Helvetica", fontSize=size, leading=size * 1.27)
        bl = ParagraphStyle("l", parent=base, leftIndent=11, bulletIndent=1, spaceAfter=1.6)
        sec = ParagraphStyle("s", parent=base, fontName="Helvetica-Bold", fontSize=size + 1.6, leading=size * 1.5, spaceBefore=6)
        right = ParagraphStyle("r", parent=base, alignment=2)
        c, doc = master["contact"], SimpleDocTemplate(str(path), pagesize=A4, leftMargin=40, rightMargin=40, topMargin=32, bottomMargin=30,
                                                      title=f"{master['name']} - Resume", author=master["name"])
        f = [Paragraph(e(master["name"]), ParagraphStyle("n", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, alignment=TA_CENTER)),
             Paragraph(e(t["headline"]), ParagraphStyle("h", parent=base, alignment=TA_CENTER, spaceAfter=2)),
             Paragraph(f'{c["phone"]} | <a href="mailto:{c["email"]}">{c["email"]}</a> | <a href="{c["linkedin"]}">{c["linkedin"].split("www.")[-1]}</a> | '
                       f'<a href="{c["github"]}">{c["github"].split("//")[-1]}</a>', ParagraphStyle("c", parent=base, alignment=TA_CENTER))]

        def heading(s):
            f.extend([Paragraph(s, sec), HRFlowable(width="100%", thickness=0.6, color="black", spaceBefore=1, spaceAfter=3)])

        def line(a, b):
            f.append(Table([[Paragraph(a, base), Paragraph(b, right)]], colWidths=[(doc.width - 12) * .76, (doc.width - 12) * .24],
                           style=TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)])))
        heading("Skills")
        f += [Paragraph(f"<b>{e(g)}:</b> {e(', '.join(s))}", base) for g, s in t["skills"].items() if s]
        heading("Experience")
        for x in t["experience"]:
            line(f"<b>{e(x['company'])}</b>, {e(x['title'])}", e(x["dates"]))
            f += [Paragraph(e(b.get("text") or bullets[b["id"]]), bl, bulletText="•") for b in x["bullets"]]
        if t.get("achievements"):
            heading("Achievements")
            f += [Paragraph(e(b.get("text") or bullets[b["id"]]), bl, bulletText="•") for b in t["achievements"]]
        heading("Education")
        for x in master["education"]:
            line(f"<b>{e(x['school'])}</b><br/>{e(x['degree'])}, {e(x['note'])}", e(x["dates"]))
        doc.build(f)
        if doc.page == 1:
            break
    return doc.page


def page(job, t):
    """The answers page. Uploaded as a Google Doc, so plain HTML."""
    e = html.escape
    out = [f"<h1>{e(job['company'])}: {e(job['title'])}</h1>", f"<p>{e(', '.join(job['places']))}</p>", f'<p><b><a href="{e(job["url"])}">Open the application</a></b></p>']
    only = [q["question"] for q in job["questions"] or [] if q.get("only_you")] + t.get("only_you", [])
    if only:
        out += ["<h2>Only you can answer</h2><ul>"] + [f"<li>{e(q)}</li>" for q in only] + ["</ul>"]
    out.append("<h2>Answers to paste</h2>")
    if job["questions"] is None:
        out.append("<p>This site doesn't publish its form, so these cover the questions it is likely to ask.</p>")
    given = t.get("answers", {})
    for q in job["questions"] or []:
        a = q.get("answer") or given.get(q["question"])
        if a:
            out.append(f"<p><b>{e(q['question'])}</b>{'' if q['required'] else ' (optional)'}<br>{e(str(a))}</p>")
    asked = {q["question"] for q in job["questions"] or []}
    out += [f"<p><b>{e(q)}</b><br>{e(str(a))}</p>" for q, a in given.items() if q not in asked]
    out += ["<h2>How you match</h2><ul>"] + [f"<li>{e(x)}</li>" for x in t["match"]] + ["</ul>", "<h2>What you don't clearly meet</h2><ul>"]
    out += [f"<li>{e(x)}</li>" for x in t["gaps"] or ["Nothing stood out."]] + ["</ul>", "<h2>What changed from your master resume</h2><ul>"]
    out += [f"<li>{e(x)}</li>" for x in t["changes"]] + ["</ul>"]
    return "<html><body>" + "\n".join(out) + "</body></html>"


def review():
    """The master resume and standard answers as one page for the person to check and correct."""
    m, a, e = load("profile/master.json"), load("profile/answers.json"), html.escape
    out = ["<h1>Master resume and standard answers</h1>", "<p>Every tailored resume and answer uses only what is on this page. Correct anything that is wrong, delete what you don't want used, and fill in the blanks.</p>",
           "<h2>Your standard answers</h2>", "<table border='1'><tr><td><b>Question</b></td><td><b>Your answer</b></td></tr>"]
    for k, v in a.items():
        if not k.startswith("_"):
            label = {"authorised_india": "Authorised to work in India", "sponsorship_india": "Need sponsorship in India", "authorised_elsewhere": "Authorised to work in other countries",
                     "sponsorship_elsewhere": "Need sponsorship in other countries", "relocate": "Cities or countries you would move to", "work_from_office": "Days a week you can work from the office",
                     "previously_worked_there": "Companies you have worked for or contracted with before", "heard_about": "Usual answer to 'How did you hear about us?'"}.get(k, k.replace("_", " ").capitalize())
            out.append(f"<tr><td>{e(label)}</td><td>{e(v) if v else 'PLEASE FILL IN'}</td></tr>")
    out += ["</table>", "<h2>Skills</h2>"] + [f"<p><b>{e(g)}:</b> {e(', '.join(x))}</p>" for g, x in m["skills"].items()] + ["<h2>Experience</h2>"]
    for x in m["experience"]:
        out += [f"<h3>{e(x['company'])}, {e(x['title'])} ({e(x['dates'])})</h3><ul>"] + [f"<li>{e(b['text'])}</li>" for b in x["bullets"]] + ["</ul>"]
    out += ["<h2>Achievements</h2><ul>"] + [f"<li>{e(b['text'])}</li>" for b in m["achievements"]] + ["</ul>", "<h2>Education</h2>"]
    out += [f"<p>{e(x['degree'])}, {e(x['school'])}, {e(x['dates'])}, {e(x['note'])}</p>" for x in m["education"]]
    PACKS.mkdir(exist_ok=True)
    (PACKS / "review.html").write_text("<html><body>" + "\n".join(out) + "</body></html>")
    return f"sha256:{hashlib.sha256((PACKS / 'review.html').read_bytes()).hexdigest()}:{PACKS / 'review.html'}"


def unanswered(job, t):
    return [q["question"] for q in job["questions"] or [] if q["required"] and not q.get("answer") and not q.get("only_you")
            and q["question"] not in t.get("answers", {}) and q["question"] not in t.get("only_you", [])]


def build(folder):
    d = PACKS / folder
    master, job, t = load("profile/master.json"), json.loads((d / "job.json").read_text()), json.loads((d / "tailored.json").read_text())
    bad = problems(t, master) + [f"required question has no answer: {q}" for q in unanswered(job, t)]
    if bad:
        print("NOT BUILT. Fix tailored.json:\n- " + "\n- ".join(bad))
        return 1
    name = re.sub(r"[^A-Za-z0-9]+", "_", f"{master['name']} {job['company']}").strip("_") + "_Resume.pdf"
    pages = pdf(t, master, d / name)
    (d / "answers.html").write_text(page(job, t))
    for p in (d / name, d / "answers.html"):
        print(f"sha256:{hashlib.sha256(p.read_bytes()).hexdigest()}:{p}")
    print(f"pages: {pages}; only you can answer: {len([q for q in job['questions'] or [] if q.get('only_you')]) + len(t.get('only_you', []))}; approved master: {master['approved']}")
    return 0 if pages == 1 else 1


if __name__ == "__main__":
    if sys.argv[1] == "review":
        sys.exit(print(review()))
    sys.exit(start(sys.argv[2]) if sys.argv[1] == "start" else build(sys.argv[2]))
