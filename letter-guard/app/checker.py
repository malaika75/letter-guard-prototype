import re
import unicodedata
from datetime import date

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")


def _norm(text):
    """AI models often write look-alike characters (non-breaking hyphen, narrow no-break space).
    Turn them into plain ones before comparing."""
    return unicodedata.normalize("NFKC", text).translate(_DASHES)


ROLE_PHRASES = ["prepared to pay", "willing to pay", "agreed fee", "request a license", "request a licence"]
RISKY = ["willful", "criminal", "fraud", "will sue", "lawsuit"]


def check(letter, c):
    """Compare every checkable fact in the letter with the case record. Returns a list of issues."""
    letter = _norm(letter)
    issues = []

    def add(kind, found, expected):
        issues.append(dict(kind=kind, found=found, expected=expected))

    urls = [u.rstrip(".,;") for u in re.findall(r"https?://[^\s)]+", letter)]
    if c["url"] not in urls:
        add("URL", urls[0] if urls else "(none)", c["url"])
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", letter)
    d = date.fromisoformat(c["first_seen"])
    long_form = f"{d.strftime('%B')} {d.day}, {d.year}"
    if c["first_seen"] not in dates and long_form not in letter:
        add("Date", dates[0] if dates else "(none)", c["first_seen"])
    amounts = [a.rstrip(",") for a in re.findall(r"\$[\d,]+", letter)]
    exp_fee = f"${c['fee']:,}"
    if exp_fee not in amounts:
        add("Amount", amounts[0] if amounts else "(none)", exp_fee)
    for a in dict.fromkeys(amounts):
        if a != exp_fee:
            add("Not in record", a, f"only {exp_fee} is in the case record")
    deadline = re.search(r"(?i)\b(?:within|no later than|not later than)\s+[^.;\n]{0,30}?\b(?:days?|weeks?|hours?)\b", letter)
    if deadline:
        add("Not in record", deadline.group(0), "no deadline in the case record, lawyer decides")
    views = re.findall(r"([\d,]+) views", letter)
    if f"{c['views']:,}" not in views:
        add("Views", views[0] if views else "(none)", f"{c['views']:,}")
    m = re.search(r"Dear (.+?) Legal Team", letter)
    if c["infringer"] not in letter:
        add("Brand name", m.group(1) if m else "(not found)", c["infringer"])
    for key, label in (("title", "Work title"), ("holder", "Rights holder")):
        if c[key] not in letter:
            add(label, "(not found)", c[key])
    lines = [ln.strip() for ln in letter.strip().splitlines() if ln.strip()]
    closing = list(re.finditer(r"(?im)^\s*(sincerely|best regards|kind regards|regards|respectfully|yours truly|best)\b.*$", letter))
    signature = letter[closing[-1].end():] if closing else " ".join(lines[-2:])
    if c["holder"] not in signature:
        add("Sender", lines[-1] if lines else "(empty)", f"letter signed by {c['holder']}")
    for ph in ROLE_PHRASES:
        if ph in letter.lower():
            add("Role mix-up", ph, "the sender asks to be paid, not the other way round")
    for w in RISKY:
        if w in letter.lower():
            add("Risky wording", w, "lawyer should decide")
    return issues
