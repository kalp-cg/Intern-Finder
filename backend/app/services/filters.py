"""My hard rules, in plain code. No network, no database, no LLM."""

import re
from dataclasses import dataclass, field

I = re.IGNORECASE

INTERN = re.compile(r"\b(intern|interns|internship|trainee|apprentice)\b", I)
SENIOR = re.compile(r"\b(senior|sr|staff|principal|lead|head|director|vp|architect)\b", I)
# First match wins.
ROLES = [
    ("ai", re.compile(r"\b(ai|a\.i\.|ml|llm|genai|gen ai|machine learning|artificial intelligence|nlp|deep learning)\b", I)),
    ("fullstack", re.compile(r"\b(full[\s-]?stack|web dev\w*|mern)\b", I)),
    ("backend", re.compile(r"\b(back[\s-]?end|python dev\w*|node(\.?js)? dev\w*|api dev\w*)\b", I)),
    ("software", re.compile(r"\b(software|sde|swe|sdet?-?1?|developer|programmer)\b", I)),
]
NOT_MY_ROLE = re.compile(
    r"\b(front[\s-]?end|ios|android|hardware|embedded|firmware|sales|marketing|product manage\w*|talent|recruit\w*"
    r"|hr|people|finance|legal|design\w*|content|business|operations|support|qa|test\w*|annotat\w*)\b", I)

HOME = re.compile(r"\b(ahmedabad|gandhinagar|gift city)\b", I)
INDIA = re.compile(r"\b(india|bharat|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|chennai|kolkata|gujarat)\b", I)
REMOTE = re.compile(r"\b(remote(ly)?|work from home|wfh|work from anywhere|distributed)\b", I)
HYBRID = re.compile(r"\bhybrid\b", I)
OPEN_TO_ALL = re.compile(r"\b(anywhere|worldwide|world|global(ly)?|international|apac|asia([\s-]pacific)?|all locations)\b", I)
FILLER = re.compile(r"\b(fully|full|first|100|only|friendly|ok|location|flexible|in|the|or|and|within|from|home|work|office|position|role)\b", I)

ABROAD = (r"(?:the\s+)?(?:u\.?s\.?a?\b|united states|america|u\.?k\b|united kingdom|e\.?u\b|european union|europe|canada"
          r"|australia|germany|france|netherlands|ireland|singapore|japan|israel|switzerland|new zealand)")
WORK_PERMIT = re.compile(
    rf"(?:authori[sz]ed to work|authori[sz]ation to work|eligible to work|right to work|legally work|work authori[sz]ation"
    rf"|work permit|work visa)[^.\n]{{0,40}}?\b(?:in|for)\s+{ABROAD}"
    rf"|\b(?:must|need to|required to)\s+(?:be\s+)?(?:currently\s+)?(?:located|based|reside|living|live)\s+(?:in|within)\s+{ABROAD}"
    rf"|\b(?:remote|based|located|work|live)\s+(?:from\s+)?anywhere\s+(?:in|within)\s+{ABROAD}"
    r"|\b(?:u\.?s\.?|united states|american|canadian|e\.?u\.?|british|uk)\s+citizen(?:s|ship)?\b", I)

UNPAID = re.compile(
    r"\bunpaid\b(?!\s+(?:leave|time|vacation|day|holiday|break|parental|sabbatical|lunch))"
    r"|\b(?:no|without|zero)\s+(?:a\s+)?(?:stipend|pay|salary|compensation)\b(?!\s*(?:cap|cut|limit|gap))"
    r"|\bstipend\s*[:\-]?\s*(?:nil|none|na|n/a|0)\b(?![,\d])"
    r"|\bvolunteer(?:ing)?\s+(?:role|position|internship|basis|opportunity)\b", I)
FEE = re.compile(
    r"\b(?:registration|application|training|enrol?lment|processing|certificat\w+|onboarding|admission|joining|course|security|refundable)"
    r"\s+(?:fees?|deposits?|charges?)\b|\bpay\s+(?:a\s+)?(?:fees?|deposit)\b", I)
FEE_IS_WARNING = re.compile(r"\b(no|not|never|without|don'?t|doesn'?t|beware|scams?|fraud\w*|fake|waived|free|zero)\b|n[’']t\b", I)

NUM = r"(\d[\d,]*(?:\.\d+)?)\s*(k|lpa|lakhs?|lacs?|l)?\b"
MONEY = re.compile(
    rf"(?P<cur>₹|\brs\.?|\binr\b)?\s*{NUM}(?:\s*(?:-|–|—|to)\s*(?:₹|rs\.?|inr)?\s*{NUM})?"
    r"(?:\s*/-)?\s*(?P<after>[^.\n;]{0,25})", I)
MONTHLY = re.compile(r"^\W*(?:inr|rupees|rs)?\W*(?:per|a|each|every)?\W*(?:month\w*|p\.?\s?m\b|mo\b)", I)
YEARLY = re.compile(r"^\W*(?:inr|rupees|rs)?\W*(?:per|a|each|every)?\W*(?:year\w*|annum|annual\w*|p\.?\s?a\b|yr\b|lpa)", I)
PAY_WORD = re.compile(r"\b(stipend|salary|compensation|ctc|pay|paid)\b[^.\n]{0,40}$", I)
BIG_MONEY = re.compile(r"^\W*(crore|cr\b|million|mn\b|billion|bn\b)", I)


@dataclass
class Verdict:
    ok: bool
    reason: str | None = None
    role_type: str | None = None
    stipend_inr: int | None = None
    stipend_text: str | None = None
    flags: list[str] = field(default_factory=list)


def is_internship(title: str, employment_type: str | None = None) -> bool:
    return bool(INTERN.search(title) or INTERN.search(employment_type or ""))


def role_type(title: str) -> str | None:
    for name, pattern in ROLES[:3]:
        if pattern.search(title) and not NOT_MY_ROLE.search(title):
            return name
    if ROLES[3][1].search(title) and not NOT_MY_ROLE.search(title):
        return "software"
    return None


def _amount(number: str, unit: str | None) -> float:
    value = float(number.replace(",", ""))
    unit = (unit or "").lower()
    return value * (1000 if unit == "k" else 100_000 if unit.startswith("l") else 1)


def find_stipend(text: str) -> tuple[int, int, str] | None:
    """Rupees per month as (low, high, original words), or None if not clearly stated."""
    for m in MONEY.finditer(text):
        low_n, low_u, high_n, high_u = m.group(2), m.group(3), m.group(4), m.group(5)
        after = m.group("after") or ""
        unit = (high_u or low_u or "").lower()
        monthly, yearly = MONTHLY.match(after), YEARLY.match(after) or unit == "lpa"
        pay_word = PAY_WORD.search(text[max(0, m.start() - 60):m.start()])
        if BIG_MONEY.match(after) or not (m.group("cur") or unit):
            continue
        if not (monthly or yearly or (m.group("cur") and pay_word)):
            continue
        low = _amount(low_n, low_u or high_u)
        high = _amount(high_n, high_u or low_u) if high_n else low
        if yearly:
            low, high = low / 12, high / 12
        if high < 500 or high > 2_000_000:
            continue
        return round(low), round(high), re.sub(r"\s+", " ", m.group(0)).strip(" ,(")
    return None


def _check_location(location: str, remote: bool | None) -> tuple[bool, str | None, str | None]:
    """Returns (ok, reject reason, flag). A job may list several places; one good place is enough."""
    parts = [p.strip() for p in re.split(r"[;|\n]|\s+/\s+", location) if p.strip()]
    if not parts:
        return True, None, "Check location: not listed"
    reason = None
    for part in parts:
        if HOME.search(part):
            return True, None, None
        is_remote = REMOTE.search(part) or (remote and not HYBRID.search(part))
        if not is_remote or HYBRID.search(part):
            reason = reason or f"Not remote and not in Ahmedabad or Gandhinagar: {part}"
            continue
        if INDIA.search(part) or OPEN_TO_ALL.search(part):
            return True, None, None
        rest = FILLER.sub(" ", REMOTE.sub(" ", part))
        rest = re.sub(r"[\W_]+", " ", rest).strip()
        if not rest:
            return True, None, "Check location: says remote, but not from where"
        reason = f"Remote, but only for: {part}"
    return False, reason, None


def evaluate(title: str, location: str, description: str, *, min_stipend: int, remote: bool | None = None,
             employment_type: str | None = None, stipend_text: str | None = None) -> Verdict:
    role = role_type(title)
    verdict = Verdict(ok=False, role_type=role, stipend_text=stipend_text)
    stipend = find_stipend(stipend_text or "") or find_stipend(description)
    if stipend:
        low, high, words = stipend
        verdict.stipend_inr, verdict.stipend_text = low, stipend_text or words

    def reject(reason: str) -> Verdict:
        verdict.reason = reason
        return verdict

    if SENIOR.search(title):
        return reject("Senior role")
    if not is_internship(title, employment_type):
        return reject("Not an internship")
    if role is None:
        return reject("Role is not full-stack, AI, backend or software")
    if m := UNPAID.search(description):
        return reject(f"Unpaid: \"{m.group(0)}\"")
    for m in FEE.finditer(description):
        start = max(description.rfind(c, 0, m.start()) for c in ".\n!?") + 1
        ends = [i for c in ".\n!?" if (i := description.find(c, m.end())) != -1]
        if not FEE_IS_WARNING.search(description[start:min(ends, default=len(description))]):
            return reject(f"Asks for a fee: \"{m.group(0)}\"")
    if m := WORK_PERMIT.search(description):
        return reject(f"Needs work permission outside India: \"{m.group(0).strip()}\"")
    ok, reason, flag = _check_location(location, remote)
    if not ok:
        return reject(reason)
    if flag:
        verdict.flags.append(flag)
    if stipend and stipend[1] < min_stipend:
        return reject(f"Stipend is below INR {min_stipend:,} a month")
    if stipend and stipend[0] < min_stipend:
        verdict.flags.append(f"Stipend range starts below INR {min_stipend:,}")
    verdict.ok = True
    return verdict
