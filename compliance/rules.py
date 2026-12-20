"""Deterministic engine: works offline, costs nothing, and is the baseline the LLM is compared with."""
import re
from datetime import date

from .schema import DateItem, EntityItem, Findings, RiskFlag

MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
_MON = "|".join(MONTHS) + "|" + "|".join(m[:3] for m in MONTHS if m != "may") + "|sept"
DATE_RES = [
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b"),
    re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<mon>{_MON})\.?,?\s+(?P<y>\d{{4}})\b", re.I),
    re.compile(rf"\b(?P<mon>{_MON})\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})\b", re.I),
    re.compile(r"\b(?P<a>\d{1,2})/(?P<b>\d{1,2})/(?P<y>\d{4})\b"),
]
MEANINGS = [
    (r"effective|commenc|entered into|start", "Effective date"),
    (r"terminat|expir|\bends?\b", "End or expiry date"),
    (r"\bdue\b|deadline|no later than|\bby\b|before", "Deadline"),
    (r"signed|executed|dated", "Signing date"),
    (r"audit|review", "Review or audit date"),
    (r"breach|incident|discovered", "Incident date"),
]
ORG = re.compile(r"\b(?:[A-Z][\w&'-]*\s+){1,5}(?:Ltd|Limited|LLC|LLP|Inc|Corporation|Corp|PLC|GmbH|Bank|University|"
                 r"Authority|Commission)\b")
PERSON = re.compile(r"\b(?:Mr|Ms|Mrs|Dr|Prof)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}")
MONEY = re.compile(r"(?:(?:USD|EUR|GBP|PKR|Rs\.?|US\$|[$€£])\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|billion|thousand|lakh|crore))?)"
                   r"|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|EUR|GBP|PKR)\b", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
LAW = re.compile(r"\b(?:GDPR|HIPAA|PCI[ -]DSS|SOX|AML|CCPA|ISO\s?27001|(?:[A-Z][a-z]+\s+){1,4}Act(?:\s+\d{4})?)\b")

# (category, severity, pattern, explanation)
RISKS = [
    ("Unlimited liability", "high", r"unlimited liability|liability (?:shall be|is) unlimited|without (?:any )?limit(?:ation)? (?:of|on) liability",
     "There is no cap on what one party may have to pay."),
    ("Personal data sharing", "high", r"(?:share|sell|transfer|disclose)[^.]{0,60}(?:personal|customer|patient|user) (?:data|information)",
     "Personal data may leave the organisation; check the legal basis and safeguards."),
    ("Plain-text credentials or data", "high", r"plain[- ]?text|unencrypted|without encryption|not encrypted",
     "Data is stored or sent without encryption."),
    ("Late breach notification", "high", r"notif[^.]{0,80}breach[^.]{0,60}within\s+(?:\w+\s+\()?(?:[4-9]|[1-9]\d+)\)?\s+(?:business |calendar )?days"
     r"|breach[^.]{0,80}notif[^.]{0,60}within\s+(?:\w+\s+\()?(?:[4-9]|[1-9]\d+)\)?\s+(?:business |calendar )?days",
     "Many rules, including GDPR, expect notice within 72 hours."),
    ("Bribery or facilitation payment", "high", r"facilitation payment|kickback|unofficial payment",
     "This wording points to possible corruption risk."),
    ("Unilateral change", "medium", r"(?:may|reserves the right to) (?:amend|modify|change|alter)[^.]{0,60}(?:without (?:prior )?notice|at any time|sole discretion)",
     "One side can change the terms without agreement."),
    ("Automatic renewal", "medium", r"automatic(?:ally)? renew\w*|auto-renew\w*|renews? automatically",
     "The agreement continues unless somebody remembers to cancel."),
    ("Termination without cause", "medium", r"terminate[^.]{0,60}(?:without cause|for any reason|without (?:prior )?notice)",
     "The agreement can end without a reason or warning."),
    ("Indefinite retention", "medium", r"(?:retain|store|keep|kept|retained)[^.]{0,60}(?:indefinitely|perpetuity|no fixed period)",
     "Data should be kept only as long as it is needed."),
    ("Late payment penalty", "medium", r"(?:penalty|late fee|interest) of\s+\d+(?:\.\d+)?\s?%[^.]{0,30}", "Late payment has a direct cost."),
    ("Waived rights", "medium", r"waives? (?:any|all|its|the) (?:right|claim)s?[^.]{0,40}", "A party gives up legal protection."),
    ("Audit gap", "low", r"(?:no|without) (?:independent )?(?:audit|audit trail|audit log)\w*|audits? (?:has|have) not been",
     "There is no independent check that controls work."),
    ("Unfinished text", "low", r"\bTBD\b|\bTBC\b|to be (?:determined|confirmed|agreed)|\[(?:insert|date|name|amount)[^\]]*\]",
     "Important details are still missing."),
]
RISKS = [(c, s, re.compile(p, re.I), w) for c, s, p, w in RISKS]


def parse_iso(m: re.Match) -> str | None:
    g = m.groupdict()
    try:
        if g.get("mon"):
            month = next(n for name, n in MONTHS.items() if name[:3] == g["mon"][:3].lower())
            return date(int(g["y"]), month, int(g["d"])).isoformat()
        if g.get("a"):
            a, b = int(g["a"]), int(g["b"])
            if a <= 12 and b <= 12 and a != b:
                return None                      # 03/04/2026 is ambiguous: never guess
            day, month = (a, b) if a > 12 or a == b else (b, a)
            return date(int(g["y"]), month, day).isoformat()
        return date(int(g["y"]), int(g["m"]), int(g["d"])).isoformat()
    except ValueError:
        return None


def meaning(text: str, start: int, end: int) -> str:
    """The keyword nearest to the date, inside the same sentence, decides what the date means."""
    left = max(text.rfind(c, 0, start) for c in ".;\n") + 1
    before, best = text[left:start], None
    for pattern, label in MEANINGS:
        for m in re.finditer(pattern, before, re.I):
            if best is None or m.end() > best[0]:
                best = (m.end(), label)
    if best:
        return best[1]
    after = text[end:end + 40].split(".")[0]
    return next((label for p, label in MEANINGS if re.search(p, after, re.I)), "Mentioned date")


def extract(text: str) -> Findings:
    dates, taken = [], []
    for rx in DATE_RES:
        for m in rx.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append(m.span())
            dates.append((m.start(), DateItem(quote=m.group(), iso=parse_iso(m), meaning=meaning(text, *m.span()))))
    entities, seen = [], set()
    for kind, rx in (("organisation", ORG), ("person", PERSON), ("money", MONEY), ("email", EMAIL), ("law", LAW)):
        for m in rx.finditer(text):
            quote = re.sub(r"^(?:The|This|By|Between|And|Under)\s+", "", m.group().strip())
            if (kind, quote.lower()) not in seen:
                seen.add((kind, quote.lower()))
                entities.append((m.start(), EntityItem(quote=quote, type=kind)))
    risks = [(m.start(), RiskFlag(quote=m.group(), category=c, severity=s, why=w))
             for c, s, rx, w in RISKS for m in rx.finditer(text)]
    in_order = lambda items: [x for _, x in sorted(items, key=lambda p: p[0])]
    return Findings(dates=in_order(dates), entities=in_order(entities), risks=in_order(risks))
