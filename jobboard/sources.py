"""One function per careers system. Each returns a list of jobs:
{id, title, url, locations, remote, posted, desc or None}. desc None = fetch later with detail()."""
import gzip
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

CORE = ["India", "United Kingdom", "Netherlands", "Switzerland", "Ireland", "Germany", "Singapore", "Australia"]
COUNTRIES = CORE + ["Sweden", "Poland", "Spain", "France", "Portugal", "Denmark", "Malaysia", "Indonesia", "Thailand", "Vietnam", "Philippines"]
_CITY = re.compile(r"bengaluru|bangalore|hyderabad|\blondon|amsterdam|z[uü]rich|dublin|berlin|munich|singapore|melbourne|sydney|stockholm|paris\b|barcelona|madrid|lisbon|warsaw|krak[oó]w|copenhagen|edinburgh|kuala lumpur|jakarta|bangkok|ho chi minh|manila", re.I)
_LIMITS = defaultdict(lambda: threading.Semaphore(3))
for _h, _n in {"boards-api.greenhouse.io": 10, "api.ashbyhq.com": 6, "apply.careers.microsoft.com": 1, "www.google.com": 2, "jpmc.fa.oraclecloud.com": 5, "jobs.apple.com": 4, "workday": 1, "explore.jobs.netflix.net": 1}.items():
    _LIMITS[_h] = threading.Semaphore(_n)
_PAUSE = {"apply.careers.microsoft.com": 1.0, "www.google.com": 0.3, "workday": 1.0, "explore.jobs.netflix.net": 0.8}


class Partial(Exception):
    """Some jobs were read before the site stopped us, or we only asked for a part."""
    def __init__(self, jobs, why=None):
        super().__init__(why)
        self.jobs, self.why = jobs, why


class OutOfTime(Exception):
    pass


deadline = None  # time.monotonic() after which no request is started


def _check(wait=0):
    if deadline and time.monotonic() + wait > deadline:
        raise OutOfTime("ran out of time")


def fetch(url, body=None, tries=4, raw=False):
    host = urllib.parse.urlsplit(url).netloc
    if host.endswith("myworkdayjobs.com"):
        host = "workday"  # all Workday companies share one rate limit
    headers = {"User-Agent": "Mozilla/5.0 (compatible; personal-job-board)", "Accept": "*/*" if raw else "application/json",
               "Accept-Encoding": "gzip", "Accept-Language": "en"}
    data = None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    for i in range(tries):
        try:
            with _LIMITS[host]:
                _check()
                with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=15) as r:
                    b = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        b = gzip.decompress(b)
                time.sleep(_PAUSE.get(host, 0))
            s = b.decode("utf-8", "replace")
            return s if raw else json.loads(s)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise
            wait = e.headers.get("Retry-After", "")
            wait = min(int(wait), 20) if wait.isdigit() else 2 * 2 ** i
            _check(wait)
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            if i == tries - 1:
                raise
            _check(2 * 2 ** i)
            time.sleep(2 * 2 ** i)


def _job(id, title, url, locations, posted=None, desc=None, remote=False):
    return {"id": str(id), "title": " ".join((title or "").split()), "url": url, "locations": [l for l in locations if l],
            "posted": posted, "desc": desc, "remote": remote}


def _ts(sec):
    return datetime.fromtimestamp(sec, timezone.utc).isoformat(timespec="seconds")


# --- shared systems -------------------------------------------------------
def greenhouse(b):
    return [_job(j["id"], j["title"], j["absolute_url"], [(j.get("location") or {}).get("name")], j.get("first_published") or j.get("updated_at"))
            for j in fetch(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs")["jobs"]]


def greenhouse_detail(b, j):
    d = fetch(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs/{j['id']}")
    return d.get("content"), None


def ashby(b):
    return [_job(j["id"], j["title"], j["jobUrl"], [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or []],
                 j.get("publishedAt"), j.get("descriptionHtml") or "", bool(j.get("isRemote")))
            for j in fetch(f"https://api.ashbyhq.com/posting-api/job-board/{b}")["jobs"] if j.get("isListed", True)]


def lever(b):
    out = []
    for j in fetch(f"https://api.lever.co/v0/postings/{b}?mode=json"):
        c = j["categories"]
        desc = (j.get("description") or "") + "".join(f"<h3>{l['text']}</h3>{l['content']}" for l in j.get("lists") or []) + (j.get("additional") or "")
        out.append(_job(j["id"], j["text"], j["hostedUrl"], c.get("allLocations") or [c.get("location")], _ts(j["createdAt"] / 1000), desc,
                        j.get("workplaceType") == "remote"))
    return out


def smartrecruiters(b):
    out, off = [], 0
    while True:
        d = fetch(f"https://api.smartrecruiters.com/v1/companies/{b}/postings?limit=100&offset={off}")
        for j in d["content"]:
            l = j["location"]
            out.append(_job(j["id"], j["name"], f"https://jobs.smartrecruiters.com/{j['company']['identifier']}/{j['id']}",
                            [l.get("fullLocation") or l.get("city")], j["releasedDate"], None, bool(l.get("remote"))))
        off += 100
        if off >= d["totalFound"]:
            return out


def smartrecruiters_detail(b, j):
    s = fetch(f"https://api.smartrecruiters.com/v1/companies/{b}/postings/{j['id']}")["jobAd"]["sections"]
    return "<br>".join((v.get("text") or "") for v in s.values() if isinstance(v, dict)), None


def _posted_on(t):
    t = (t or "").lower()
    n = 0 if "today" in t else 1 if "yesterday" in t else int((re.search(r"\d+", t) or ["31"])[0]) + ("+" in t)
    return (datetime.now(timezone.utc) - timedelta(days=n)).date().isoformat()


def _location_facet(facets):
    """Pick the filter that best covers our countries and cities."""
    best = {}

    def walk(fs):
        for f in fs:
            vals = f.get("values") or []
            if vals and "values" in vals[0]:
                walk(vals)
                continue
            if not re.search("location|country|city|state", f.get("facetParameter") or "", re.I):
                continue
            hit = [v for v in vals if v.get("descriptor") in COUNTRIES or _CITY.search(v.get("descriptor") or "")]
            if hit:
                n = sum(v.get("count", 0) for v in hit)
                if n > best.get("n", 0):
                    best.update(n=n, param=f["facetParameter"], ids=[v["id"] for v in hit])
    walk(facets)
    return {best["param"]: best["ids"]} if best else {}


def workday(b, cap=160):
    host, tenant, site = b.split("/")
    base = f"https://{host}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{tenant}/{site}/jobs"
    q = {"limit": 20, "offset": 0, "searchText": "software engineer", "appliedFacets": {}}
    first = fetch(api, q, tries=1)
    q["appliedFacets"] = _location_facet(first.get("facets") or [])
    if not q["appliedFacets"]:
        if first["total"]:
            raise RuntimeError("no location filter found")
        return []
    out, total = [], None
    while total is None or q["offset"] < min(total, cap):
        try:
            d = fetch(api, q, tries=1)
        except (OutOfTime, urllib.error.HTTPError):
            if out:
                raise Partial(out)
            raise
        total = total or d["total"]
        for j in d["jobPostings"]:
            if j.get("externalPath"):
                loc = j.get("locationsText") or ""
                unknown = bool(re.fullmatch(r"\d+ Locations", loc)) or not loc
                x = _job(j["externalPath"].rsplit("/", 1)[-1], j["title"], f"{base}/{site}{j['externalPath']}", [] if unknown else [loc], _posted_on(j.get("postedOn")))
                x["unknown_place"], x["path"] = unknown, j["externalPath"]
                out.append(x)
        q["offset"] += 20
        if not d["jobPostings"]:
            break
    return out


def workday_detail(b, j):
    host, tenant, site = b.split("/")
    d = fetch(f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{j['path']}", tries=1)["jobPostingInfo"]
    return d.get("jobDescription"), [d.get("location")] + (d.get("additionalLocations") or [])


# --- companies with their own site ----------------------------------------
def amazon(_):
    out = []
    for c in ["IND", "GBR", "NLD", "CHE", "IRL", "DEU", "SGP", "AUS", "SWE", "POL", "ESP", "FRA", "PRT", "DNK", "MYS", "IDN", "THA", "VNM", "PHL"]:
        off = 0
        while off < 500:
            d = fetch("https://www.amazon.jobs/en/search.json?" + urllib.parse.urlencode(
                {"base_query": "software engineer", "normalized_country_code[]": c, "category[]": "software-development", "result_limit": 100, "offset": off, "sort": "recent"}))
            for j in d["jobs"]:
                locs = [json.loads(l).get("normalizedLocation") for l in j.get("locations") or []] or [j.get("normalized_location")]
                out.append(_job(j["id_icims"], j["title"], "https://www.amazon.jobs" + j["job_path"], locs,
                                datetime.strptime(j["posted_date"], "%B %d, %Y").date().isoformat(), j.get("basic_qualifications") or ""))
            off += 100
            if off >= d["hits"]:
                break
    return out


def google(_):
    out = []
    for country in COUNTRIES:
        for page in range(1, 11):
            s = fetch("https://www.google.com/about/careers/applications/jobs/results/?" + urllib.parse.urlencode(
                {"q": "software engineer", "location": country, "sort_by": "date", "page": page}), raw=True)
            m = re.search(r"AF_initDataCallback\(\{key: 'ds:1'.*?data:(\[.*?\]), sideChannel", s, re.S)
            if not m:
                raise RuntimeError("page layout changed")
            d = json.loads(m[1])
            for j in d[0] or []:
                out.append(_job(j[0], j[1], f"https://www.google.com/about/careers/applications/jobs/results/{j[0]}",
                                [l[0] for l in j[9] or []], _ts(j[12][0]), j[4][1] if j[4] else ""))
            if not d[0] or page * 20 >= d[2]:
                break
    return out


def microsoft(_):
    # Microsoft limits how fast we can read, so runs alternate: India, then two other countries.
    out, others = [], CORE[1:]
    h = int(time.time() // 3600)
    for country in ["India"] if h % 2 == 0 else [others[h % 7], others[(h + 1) % 7]]:
        start = 0
        while start < 100:
            try:
                d = _ms_page(country, start)
            except urllib.error.HTTPError as e:
                if e.code == 429 and out:
                    raise Partial(out)
                raise
            for j in d["positions"]:
                out.append(_job(j["id"], j["name"], "https://apply.careers.microsoft.com" + j["positionUrl"], j["locations"], _ts(j["postedTs"]),
                                None, j.get("workLocationOption") == "remote"))
            start += len(d["positions"])
            if not d["positions"] or start >= d["count"]:
                break
    raise Partial(out)


def _ms_page(country, start):
    return fetch("https://apply.careers.microsoft.com/api/pcsx/search?" + urllib.parse.urlencode(
                {"domain": "microsoft.com", "query": "software engineer", "location": country, "start": start, "sort_by": "timestamp"}), tries=2)["data"]


def microsoft_detail(_, j):
    return fetch(f"https://apply.careers.microsoft.com/api/pcsx/position_details?position_id={j['id']}&domain=microsoft.com&hl=en", tries=2)["data"]["jobDescription"], None


def _apple_data(url, key):
    m = re.search(r'__staticRouterHydrationData = JSON\.parse\((".*?")\);', fetch(url, raw=True), re.S)
    if not m:
        raise RuntimeError("page layout changed")
    return json.loads(json.loads(m[1]))["loaderData"][key]


def apple(_):
    where = "india-INDC+united-kingdom-GBR+netherlands-NLD+switzerland-CHE+ireland-IRL+germany-DEU+singapore-SGP+australia-AUS"
    out = []
    for page in range(1, 21):
        d = _apple_data(f"https://jobs.apple.com/en-in/search?search=software%20engineer&sort=newest&location={where}&page={page}", "search")
        for j in d["searchResults"]:
            out.append(_job(j["positionId"], j["postingTitle"], f"https://jobs.apple.com/en-in/details/{j['positionId']}",
                            [", ".join(x for x in (l.get("city") or l.get("name"), l.get("countryName")) if x) for l in j["locations"]], j["postDateInGMT"][:19] + "+00:00"))
        if not d["searchResults"] or page * 20 >= d["totalRecords"]:
            break
    return out


def apple_detail(_, j):
    d = _apple_data(j["url"], "jobDetails")["jobsData"]
    return "\n".join(str(d.get(k) or "") for k in ("description", "minimumQualifications")), None


_JPM = "https://jpmc.fa.oraclecloud.com/hcmRestApi/resources/latest/"


def jpmorgan(_):
    def page(loc, off, limit=100):
        f = f"findReqs;siteNumber=CX_1001,facetsList=LOCATIONS,keyword=software engineer,limit={limit},offset={off},sortBy=POSTING_DATES_DESC" + (f",selectedLocationsFacet={loc}" if loc else "")
        return fetch(_JPM + "recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder=" + urllib.parse.quote(f, safe=";=,"))["items"][0]
    out = []
    for f in page(None, 0, 1)["locationsFacet"]:
        if f["Name"] not in COUNTRIES:
            continue
        off = 0
        while off < 600:
            d = page(f["Id"], off)
            for j in d["requisitionList"]:
                out.append(_job(j["Id"], j["Title"], f"https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/{j['Id']}",
                                [j["PrimaryLocation"]] + [s.get("Name") for s in j.get("secondaryLocations") or []], j["PostedDate"]))
            off += 100
            if off >= d["TotalJobsCount"] or not d["requisitionList"]:
                break
    return out


def jpmorgan_detail(_, j):
    d = fetch(_JPM + "recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=" + urllib.parse.quote(f'ById;Id="{j["id"]}",siteNumber=CX_1001', safe=";=,"))["items"][0]
    return "\n".join(d.get(k) or "" for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")), None


_GS = "https://api-higher.gs.com/gateway/api/v1/graphql"


def goldman(_):
    q = ("query GetRoles($searchQueryInput: RoleSearchQueryInput!) { roleSearch(searchQueryInput: $searchQueryInput) { totalCount items { "
         "jobTitle locations { state country city } status externalSource { sourceId } } } }")
    out, page = [], 0
    while page < 15:
        d = fetch(_GS, {"operationName": "GetRoles", "query": q, "variables": {"searchQueryInput": {
            "page": {"pageSize": 20, "pageNumber": page}, "sort": {"sortStrategy": "POSTED_DATE", "sortOrder": "DESC"},
            "filters": [], "experiences": ["PROFESSIONAL"], "searchTerm": "software engineer"}}})["data"]["roleSearch"]
        for j in d["items"]:
            n = j["externalSource"]["sourceId"]
            out.append(_job(n, j["jobTitle"], f"https://higher.gs.com/roles/{n}", [", ".join(x for x in (l["city"], l["state"], l["country"]) if x) for l in j["locations"]]))
        page += 1
        if not d["items"] or page * 20 >= d["totalCount"]:
            break
    return out


def goldman_detail(_, j):
    q = "query GetRoleById($externalSourceId: String!, $externalSourceFetch: Boolean) { role(externalSourceId: $externalSourceId, externalSourceFetch: $externalSourceFetch) { descriptionHtml } }"
    return fetch(_GS, {"operationName": "GetRoleById", "query": q, "variables": {"externalSourceId": j["id"], "externalSourceFetch": False}})["data"]["role"]["descriptionHtml"], None


_NFLX = "https://explore.jobs.netflix.net/api/apply/v2/jobs"


def netflix(_):
    out = []
    for country in ["India", "Netherlands", "Poland", "United Kingdom", "Singapore"]:
        start = 0
        while start < 50:
            d = fetch(_NFLX + "?" + urllib.parse.urlencode({"domain": "netflix.com", "query": "software engineer", "location": country, "start": start, "num": 10, "sort_by": "new"}))
            out += [_job(j["id"], j["name"], j["canonicalPositionUrl"], j["locations"], _ts(j["t_create"]), None, j.get("work_location_option") == "remote") for j in d["positions"]]
            start += 10
            if not d["positions"] or start >= d["count"]:
                break
    return out


def netflix_detail(_, j):
    return fetch(f"{_NFLX}/{j['id']}?domain=netflix.com", tries=2)["job_description"], None


def lister(system, board):
    return globals()[board if system == "direct" else system]


def detailer(system, board):
    return globals().get((board if system == "direct" else system) + "_detail")
