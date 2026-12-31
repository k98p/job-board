"""Decides whether a job fits: role, place, experience and visa. Changing this file makes the next run re-check every job."""
import html
import re

YEARS = 5.5          # your experience
HOME = {"Bengaluru", "Hyderabad", "India", "Remote (India)", "Anywhere"}  # no visa needed

I = re.I
FDE = re.compile(r"forward[\s-]+deployed|\bfde\b|deployment engineer", I)
BACKEND = re.compile(r"back[\s-]?end|server[\s-]?side|distributed systems|\b(java|golang|go|python|scala|kotlin) (software )?(engineer|developer)|\bapi engineer", I)
GENERIC = re.compile(r"software (development |dev )?engineer|software engineering\b|software developer|\bsde\b|\bswe\b|"
                     r"members? of technical staff|\bmts\b|\bsmts\b|product engineer\b|platform engineer|infrastructure engineer|application developer", I)
FULL = re.compile(r"full[\s-]?stack", I)
WRONG_LEVEL = re.compile(r"\bintern(ship)?s?\b|new grad|graduate|campus|university|apprentice|working student|\bjunior\b|\bjr\b|early career|"
                         r"entry[\s-]level|principal|director|\bmanager|\bmanagement\b|distinguished|\bhead of|\bvp\b|vice president|architect\b|\bfellow\b|contract(or)?\b", I)
WRONG_FIELD = re.compile(r"front[\s-]?end|\bios\b|android|\bmobile\b|embedded|firmware|silicon|hardware|\basic\b|\bfpga\b|\brtl\b|"
                         r"in test\b|\bsdet\b|\bqa\b|\btest(ing)? (engineer|automation)|quality|sales|support engineer|\bui\b|robotics|"
                         r"\bgraphics|\bgpu\b|compiler|kernel|\bbios\b|mainframe|salesforce developer|\bsap\b|autonom|simulation|game(play)? |consultant|trainer|counsel|recruit|marketing|\bIT engineer|engineer\W+test\b|enablement|\b\w+[\s-]speaking", I)
STAFFISH = re.compile(r"(?<!technical )\bstaff\b|\blead\b", I)


def role(title):
    """Role label, or None when the title is the wrong job or level."""
    if WRONG_LEVEL.search(title) or WRONG_FIELD.search(title):
        return None
    if FDE.search(title):
        return "Forward deployed"
    if BACKEND.search(title):
        return "Backend"
    if FULL.search(title):
        return "Full stack"
    if GENERIC.search(title):
        return "Software engineer"
    return None


# --- places ---------------------------------------------------------------
_NOT_THERE = (r"(?![\s,(\-]+(CA|OH|FL|NY|NH|CT|ON|KY|GA|TX|NJ|WI|MA|NS|VA|PA|California|Ohio|Florida|New York|New Hampshire|"
              r"Connecticut|Ontario|Kentucky|Canada|Nova Scotia|Sindh|Pakistan)\b)")
REGIONS = ["India", "SE Asia & Australia", "Europe", "US", "Remote", "Work from anywhere"]
_P = {
    "India": {"Bengaluru": "bengaluru|bangalore|blr", "Hyderabad": "hyderabad"},
    "SE Asia & Australia": {"Singapore": "singapore", "Kuala Lumpur": "kuala lumpur|petaling jaya", "Jakarta": "jakarta", "Bangkok": "bangkok",
                            "Ho Chi Minh City": "ho chi minh|saigon", "Hanoi": "ha ?noi", "Manila": "manila|taguig|makati",
                            "Melbourne": "melbourne|cremorne", "Sydney": "sydney"},
    "Europe": {"London": "london", "Amsterdam": "amsterdam", "Zurich": "z[uü]rich", "Geneva": "geneva|lausanne", "Dublin": "dublin", "Berlin": "berlin",
               "Munich": "munich|m[uü]nchen", "Hamburg": "hamburg", "Stockholm": "stockholm", "Paris": "paris", "Barcelona": "barcelona", "Madrid": "madrid",
               "Lisbon": "lisbon|lisboa", "Porto": "porto", "Warsaw": "warsaw|warszawa", "Krakow": "krak[oó]w", "Copenhagen": "copenhagen|københavn",
               "Edinburgh": "edinburgh", "Manchester": "manchester", "Cambridge": "cambridge(?=,? *(uk|united kingdom|england))"}}
# A target country named without one of the cities above still counts.
_C = {
    "SE Asia & Australia": {"Malaysia": "malaysia", "Indonesia": "indonesia", "Thailand": "thailand", "Vietnam": "viet ?nam", "Philippines": "philippines", "Australia": "australia"},
    "Europe": {"UK": "uk|united kingdom|england|scotland", "Netherlands": "netherlands", "Switzerland": "switzerland", "Ireland": "ireland", "Germany": "germany",
               "Sweden": "sweden", "Poland": "poland", "Spain": "spain", "France": "france", "Portugal": "portugal", "Denmark": "denmark"}}
CITIES = [(n, re.compile(rf"\b({p})\b{_NOT_THERE}", I)) for d in _P.values() for n, p in d.items()]
LANDS = [(n, r, re.compile(rf"\b({p})\b", I)) for r, d in _C.items() for n, p in d.items()]
REGION = {n: r for t in (_P, _C) for r, d in t.items() for n in d}
REGION.update({"India": "India", "US": "US", "Remote (India)": "Remote", "Remote (Europe)": "Remote", "Remote (SE Asia & Australia)": "Remote",
               "Remote (country not stated)": "Remote", "Anywhere": "Work from anywhere"})
INDIA = re.compile(r"\bindia\b", I)
REMOTE = re.compile(r"\bremote\b|work from home|home[\s-]based", I)
ANYWHERE = re.compile(r"\banywhere\b(?! in (?!the world))|\bworldwide\b|\bglobal(ly)?\b|remote\W+international", I)
_EU = re.compile(r"\b(emea|europe|eu|european union)\b", I)
_APAC = re.compile(r"\b(apac|asia|asia[\s-]pacific|sea)\b", I)
US = re.compile(r"\b(united states|usa|u\.s\.|us|america|americas|namer|amer|san francisco|new york|nyc|seattle|austin|boston|chicago|denver|palo alto|mountain view|"
                r"menlo park|sunnyvale|san jose|los angeles|atlanta|washington|dallas|san mateo|redmond|bellevue|miami|santa clara)\b|"
                r",\s*(CA|NY|WA|TX|MA|IL|CO|GA|NC|VA|NJ|PA|OR|AZ|FL|UT|DC)\b", I)
# A bare "Remote" gives no country. Anything left over names a place we don't target.
_BARE = re.compile(r"remote|hybrid|friendly|first|only|fully|100%|work|from|home|based|distributed|virtual|multiple|locations?|[\W\d_]", I)


def places(locations, remote=False):
    """Target places named in a job's locations. Empty = not a target."""
    found, us = [], False
    for loc in locations:
        for part in re.split(r"[;|•]|\bor\b", loc or ""):
            hits = [n for n, rx in CITIES if rx.search(part)]
            lands = [(n, r) for n, r, rx in LANDS if rx.search(part)]
            is_remote = bool(REMOTE.search(part))
            in_us = bool(US.search(part))
            if hits:
                found += hits
            elif INDIA.search(part):
                rest = re.sub(r"india|multiple|locations?|remote|hybrid|\bIN\b|[\W_]", "", part, flags=I)
                if is_remote or (remote and not rest):
                    found.append("Remote (India)")
                elif not rest:
                    found.append("India")
            elif lands and not in_us:
                found += [f"Remote ({r})" if is_remote or remote else n for n, r in lands]
            elif ANYWHERE.search(part) and not in_us:
                found.append("Anywhere")
            elif (is_remote or remote) and _EU.search(part) and not in_us:
                found.append("Remote (Europe)")
            elif (is_remote or remote) and _APAC.search(part) and not in_us:
                found.append("Remote (SE Asia & Australia)")
            elif is_remote and not _BARE.sub("", part):
                found.append("Remote (country not stated)")
            us = us or in_us
    if remote and not any(l and l.strip() for l in locations):
        found.append("Remote (country not stated)")
    found = list(dict.fromkeys(found))
    if us:  # a bare "Remote" next to US offices means US remote
        found = [f for f in found if f != "Remote (country not stated)"] or ["US"]
    return found


def regions(where):
    return sorted({REGION[p] for p in where}, key=REGIONS.index)


# --- description ----------------------------------------------------------
def text(raw):
    t = html.unescape(html.unescape(raw or ""))
    t = re.sub(r"(?i)</(p|li|h\d|div|ul|tr)>|<br\s*/?>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t).replace("\u00a0", " ").replace("’", "'")
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", t)).strip()


_WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
_PREFERRED = re.compile(r"\n[^\n]{0,40}(preferred (qualif|skill|exper|requir)|nice[\s-]to[\s-]have|good to have|bonus (points|if)|"
                        r"what will set you apart|ideally,? you|preferred\s*:)[^\n]*\n", I)
_YEARS = re.compile(r"(?<![\d.$£€])(\d{1,2})(?:\.\d)?\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(\d{1,2})\s*\+?)?\s*(?:or more\s*)?(?:years?|yrs?)\b", I)
_EXP = re.compile(r"experience|working|building|developing|software|engineering|professional|industry|programming|coding|hands[\s-]on|background", I)
_HISTORY = re.compile(r"(last|past|next|over the|for (over|more than)|founded|vest|within|after|every|age[ds]?|history)\W*(\w+\W+)?$", I)


def years(desc):
    """(min, max or None, the line it came from), or None when not stated."""
    t = "\n" + desc + "\n"
    cut = _PREFERRED.search(t)
    if cut and cut.start() > 200:
        t = t[:cut.start()]
    t = re.sub(r"\b(" + "|".join(_WORDS) + r")\b(?=[\s+()\d-]*(or more |\+ ?)?(years?|yrs?)\b)", lambda m: _WORDS[m[1].lower()], t, flags=I)
    t = re.sub(r"(\d+)\s*\(\s*\d+\s*\)", r"\1", t)
    best = None
    for m in _YEARS.finditer(t):
        a, b = int(m[1]), int(m[2]) if m[2] else None
        line_start, line_end = t.rfind("\n", 0, m.start()) + 1, t.find("\n", m.end())
        line = t[line_start:line_end]
        near = t[max(line_start, m.start() - 90):min(line_end, m.end() + 110)]
        if a > 20 or (b and b <= a) or not _EXP.search(near) or _HISTORY.search(t[max(line_start, m.start() - 30):m.start()]):
            continue
        if best is None or a > best[0]:
            off = m.start() - line_start
            best = (a, b, line[max(0, off - 40):off + 110].strip(" -•*"))
    return best


def years_ok(y):
    # A "3-5 years" job still suits someone at 5.5, so allow one year over the top.
    return y is None or (y[0] <= YEARS and (y[1] is None or y[1] + 1 > YEARS))


_SPONSOR_YES = re.compile(r"we (do |can |will |also )?(sponsor|offer (visa|sponsorship)|provide (visa|sponsorship))|visa sponsorship (is |may be )?(available|offered|provided|possible)|"
                          r"(offer|provide|support|include)s?\b[^.\n]{0,60}\b(visa (sponsorship|support)|relocation (and|&) visa)|sponsorship\s*:?\s*(yes|available)|"
                          r"(eligible|open) (for|to) (visa )?sponsor", I)
_SPONSOR_NO = re.compile(r"(not|unable|cannot|can't|won't|don't|doesn't|no)\b[^.\n]{0,60}\bsponsor|without\b[^.\n]{0,50}\bsponsor|sponsorship[^.\n]{0,30}\b(not|unavailable)\b|"
                         r"must (already )?(have|hold|possess)[^.\n]{0,40}(right to work|work authori[sz]ation|work permit)|(u\.?s\.?|united states) citizen|security clearance|"
                         r"citizens? (only|or permanent resident)|singaporeans? only", I)
_US_ONLY = re.compile(r"(based|located|reside|residing|live|living) (in|within) (the )?(united states|u\.?s\.?a?\b|canada)|authori[sz]ed to work in (the )?(united states|u\.?s)", I)


def sponsorship(desc):
    if re.search(r"we do sponsor visas", desc, I):
        return "yes"
    if _SPONSOR_NO.search(desc):
        return "no"
    return "yes" if _SPONSOR_YES.search(desc) else "unknown"


_LANG = "german|french|dutch|spanish|italian|portuguese|polish|swedish|danish|norwegian|finnish|japanese|mandarin|chinese|korean|cantonese|vietnamese|thai|bahasa|hebrew|arabic|turkish"
_NEEDS_LANG = re.compile(rf"(fluen\w*|native|proficien\w*|business[\s-]level|\b[bc][12]\b|professional)[^.\n]{{0,40}}\b({_LANG})\b|\b({_LANG})\b[^.\n]{{0,25}}(fluen|native|proficien|required|mandatory|\b[bc][12]\b)", I)
_LANG_OPTIONAL = re.compile(r"plus|bonus|nice|advantage|asset|benefi|prefer|desir|optional|not (required|necessary|needed)|don't|or english|english or|helpful|welcome", I)
_WORLD = re.compile(r"work (from|remotely from) anywhere( in the world)?(?! (with)?in (the )?(us|u\.s|united|canada|europe))|anywhere in the world|hire (people )?(globally|worldwide|anywhere)|fully distributed (across|around) the world", I)


def other_language(desc):
    """True when the job is written in, or requires, a language other than English."""
    words = re.findall(r"[a-zà-ÿ]+", desc.lower())
    if len(words) > 60 and sum(w in ("the", "and", "of", "to", "with") for w in words) < len(words) * 0.05:
        return True
    for m in _NEEDS_LANG.finditer(desc):
        a, b = desc.rfind("\n", 0, m.start()) + 1, desc.find("\n", m.end())
        if not _LANG_OPTIONAL.search(desc[a:b if b > 0 else None]):
            return True
    return False


def judge(job, desc):
    """Second look, once we have the description. Returns (fields, None) or (None, why not)."""
    where = places(job["locations"], job.get("remote", False))
    if not where:
        return None, "location"
    y = years(desc)
    if not years_ok(y):
        return None, "experience"
    if STAFFISH.search(job["title"]) and y is None:
        return None, "staff or lead with no experience stated"
    if other_language(desc):
        return None, "needs another language"
    if where == ["Remote (country not stated)"] and _WORLD.search(desc):
        where = ["Anywhere"]
    visa = "not needed" if set(where) & HOME else sponsorship(desc)
    if where == ["US"] and visa != "yes":
        return None, "US without sponsorship"
    if where == ["Remote (country not stated)"] and _US_ONLY.search(desc):
        return None, "remote limited to US or Canada"
    return {"places": where, "visa": visa, "role": role(job["title"]),
            "years": None if y is None else (f"{y[0]}–{y[1]}" if y[1] else f"{y[0]}+"),
            "years_min": None if y is None else y[0], "years_text": None if y is None else y[2]}, None
