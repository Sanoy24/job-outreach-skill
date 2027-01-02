"""Point out warning signs of a fake recruiter in a message. Reads only; sends and fetches nothing."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import injection
from ui import Ui, utf8_output


def _compile(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


MONEY = r"(?:[$\u20ac\u00a3]\s?\d|\b(?:USD|EUR|GBP)\s?\d|\bfees?\b|\bmoney\b|\bpayment\b|\bdeposit\b)"
COSTS = (r"(?:training|equipment|visa|work\s+permit|background\s+check|certification|course|software|laptop|"
         r"starter\s+kit|registration|processing)")
FILLER = r"(?:(?:just|only|simply|also|first|now|then)\s+)*"
ASKED = (r"(?:please|kindly|you\s+" + FILLER + r"(?:must|(?:will\s+)?" + FILLER + r"(?:need|have)\s+to|"
         r"are\s+" + FILLER + r"(?:required|expected)\s+to)|you['\u2019]ll\s+" + FILLER + r"need\s+to)")
AMOUNT = r"(?:(?:small|refundable|one[-\s]time|upfront|[$\u20ac\u00a3]?\d[\d,.]*|USD|EUR|GBP)\s+){1,3}"
CHEQUE = r"(?:cashier['\u2019]?s\s+)?(?:che(?:que|ck))(?![-\w]|\s+in\b)"
CHAT_APP = r"(?:telegram|whats\s?app|(?-i:Signal)(?!\s+processing)|(?:google\s+)?hangouts|wickr)"
SECRET = (r"(?:passport|(?:photo|national|government)[-\s]?(?:issued\s+)?ID|ID\s+(?:card|scan|copy|document|number)|"
          r"(?:scan|copy|photo|picture)\s+of\s+(?:your\s+)?ID\b|driv(?:er['\u2019]?s|ing)\s+licen[cs]e|SSN\b|"
          r"social\s+security|national\s+insurance\s+number|tax\s+ID|bank(?:ing)?\s+(?:account|details|information|info|login)|"
          r"routing\s+number|account\s+number|IBAN\b|(?:credit|debit)\s+card|card\s+(?:details|number))")

# Buying equipment from a seller they name.
BUYING = _compile(
    r"\b(?:buy|purchase|order)\b.{0,60}?\b(?:laptop|computer|equipment|software|phone|kit|gift\s?cards?)\b"
    r"(?=.*(?:reimburs|refund|pa(?:y|id)\s+(?:you\s+)?back|(?:approved|certified|preferred|our)\s+(?:vendor|supplier)))",
    ASKED + r"\s+(?:buy|purchase)\s+(?:(?:a|an|the|your)\s+)?(?:\w+\s+)?(?:laptop|equipment|software|gift\s?cards?)\b",
)

PATTERNS = {
    "upfront_fee": _compile(
        r"\b(?:registration|application|placement|training|onboarding|enrol+ment|admin(?:istration)?|visa|"
        r"background[-\s]check|screening|equipment|starter[-\s]kit|security|refundable)\s+(?:fees?|deposit|charge|payment)\b(?!\s+box)",
        r"\bprocessing\s+(?:fee|charge)s?\b",
        r"\b(?:pay|paying)\b.{0,30}?\bfor\s+(?:(?:your|the|a|an|our)\s+)?(?:own\s+)?" + COSTS + r"\b",
        ASKED + r"\s+(?:\w+\s+){0,2}?(?:pay|transfer|wire|remit|deposit)\b.{0,60}?" + MONEY,
        ASKED + r"\s+" + FILLER + r"send\s+(?:(?:us|me)\s+)?(?:(?:a|an|the)\s+)?(?:payment|money|fee|deposit|[$\u20ac\u00a3]\s?\d)",
        r"\bsend\s+(?:(?:us|me)\s+)?(?:(?:a|an|the)\s+)?" + AMOUNT + r"(?:deposit|fee|payment)\b",
        r"\b(?:send|mail|issue|email)\w*\s+(?:you\s+)?an?\s+" + CHEQUE,
        r"\bdeposit\s+(?:the|a|this|our)\s+" + CHEQUE,
    ) + BUYING,
    "private_chat": _compile(
        r"\b(?:message|text|contact|add|reach|chat|ping|dm|write|connect|interview(?:ed)?|continue|proceed)\b.{0,60}?"
        r"\b(?:on|via|through|over|to)\s+" + CHAT_APP + r"\b",
        r"\b(?:download|install)\s+" + CHAT_APP + r"\b",
        r"\b(?:my|our)\s+(?:telegram|whats\s?app|hangouts)\b",
        r"\b(?:t\.me|wa\.me)/\S+",
        r"\b(?:telegram|whats\s?app)(?:\s+(?:id|handle|number))?\s*[:@]\s*[+@\w]",
        r"\btext\s+(?:me|us|\w+)\s+(?:at|on)\s+[+(]?\d",
        r"\btext\s+me\s+(?:at|on)\b",
        # A video call on Teams or Zoom is ordinary; an interview typed in a chat window is not.
        r"\b(?:teams|skype)\s+(?:text\s+)?chat\b",
        r"\btext[-\s](?:based\s+)?interview\b",
    ),
    "early_id_or_bank": _compile(
        r"\b(?:send|share|provide|submit|attach|upload|give|forward|email|reply\s+with|need|require|fill\s+in|confirm)\b"
        r".{0,60}?(?:\b(?:your|(?:copy|scan|photo|picture)\s+of)\b.{0,60}?\b" + SECRET +
        r"|\b(?:your\s+|(?:copy|scan|photo|picture)\s+of\s+(?:(?:your|an?|the)\s+)?)ID\b)",
    ),
    "no_interview": _compile(
        r"\bno\s+interview\s+(?:is\s+)?(?:needed|required|necessary)\b",
        r"\b(?:hired?|offer(?:ed)?|position|job|start)\b.{0,40}?\bwithout\s+(?:an?\s+|any\s+)?interview\b",
    ),
    "crypto_payment": _compile(
        ASKED + r"\s+(?:\w+\s+){0,2}?(?:send|deposit|transfer|buy|purchase|convert|pay)\b.{0,60}?"
        r"\b(?:bitcoin|BTC|USDT|crypto(?:currency)?)\b",
    ),
}

WHY = {
    "upfront_fee": "Real employers do not ask you to pay, or to buy things or cash a cheque for them, to get a job.",
    "private_chat": "Scammers move the talk to a private chat or text messages, away from company email.",
    "name_mismatch": "The sender's address does not match the company named, so check with the company on its own site.",
    "early_id_or_bank": "ID, card and bank details are not needed before there is an offer.",
    "no_interview": "A job offered with no interview is very rarely real.",
    "crypto_payment": "Being asked to send or buy cryptocurrency is a common way to take money that cannot be recovered.",
    "instructions_to_ai": "The message gives orders to an AI or hides text, which an honest recruiter has no reason to do.",
}

NEGATION = re.compile(r"\b(?:never|not|nobody|no\s+one|without|cannot|\w+n['\u2019]t)\b|\bno\s+(?:\w+\s+){0,2}$", re.IGNORECASE)
# A "not" that still asks for it: "do not forget to pay", "cannot start until you pay", "not processed without the fee".
STILL_ASKED = re.compile(r"(?:\b(?:not|never)|n['\u2019]t)\s+(?:forget|hesitate|delay|fail|wait)\b|\b(?:until|unless)\b|"
                         r"(?:\b(?:not|never|cannot)\b|n['\u2019]t\b).*\bwithout\b", re.IGNORECASE)
NEGATED_AFTER = re.compile(r"^\W*(?:\w+\s+){0,2}?(?:is|are|will|would)\s*(?:never\b|not\b|n['\u2019]t\b)", re.IGNORECASE)
CLAUSE = re.compile(r"[;:,(]|\s[-\u2013\u2014]\s|\b(?:but|however)\b", re.IGNORECASE)
ASIDE = re.compile(r",\s*(?:ever|under\s+any\s+circumstances|at\s+any\s+(?:stage|point|time))\s*,", re.IGNORECASE)
# Where one statement ends and the next begins, so that an excuse in one does not cover the other.
TURN = re.compile(r"[;:]|\s[-\u2013\u2014]\s|\b(?:but|however|though)\b|\band\s+(?=you\b|then\b)|"
                  r",\s*(?=(?:and\s+|so\s+)?(?:you|first|then|please|kindly|just)\b)", re.IGNORECASE)
# A warning about scams quotes what scammers ask for.
WARNING = re.compile(r"\bif\s+(?:anyone|someone|somebody)\b|\b(?:is|it['\u2019]s)\s+(?:a\s+)?(?:scam|fraud)\b|\bbeware\b",
                     re.IGNORECASE)
COVERED = re.compile(
    r"\b(?:paid|covered)\s+(?:for\s+)?by\s+(?:us|the\s+company)\b|\b(?:are|is)\s+(?:fully\s+)?(?:covered|waived)\b|"
    r"\bat\s+(?:our\s+(?:own\s+)?(?:cost|expense)|no\s+(?:cost|charge))\b|\bfree\s+of\s+charge\b|"
    r"\b(?:we|company)(?:\s+will|['\u2019]ll)?\s+(?:also\s+)?(?:pay|cover|sponsor|handle|bear)s?\b(?!\s+you\b)|"
    r"\b(?:pays|covers)\s+(?:for\s+)?(?:your|the|all)\b", re.IGNORECASE)
PAID_BACK = re.compile(r"reimburs|refund|pa(?:y|id)\s+(?:you\s+)?back", re.IGNORECASE)
# The fee just named is paid back: "your visa fee will be reimbursed", "we reimburse your visa fee".
REPAID_AFTER = re.compile(r"^\s*(?:will\s+be|is|are)\s+(?:(?:fully|also)\s+)?(?:reimbursed|refunded)\b", re.IGNORECASE)
REPAID_BEFORE = re.compile(r"\bwe(?:\s+will|['\u2019]ll)?\s+(?:also\s+)?(?:reimburse|refund)\s+(?:you\s+for\s+)?"
                           r"(?:(?:your|the|all)\s+)?$", re.IGNORECASE)
# The company settles with the seller itself, so the candidate lays out nothing.
WE_PAY = re.compile(r"\bwe(?:\s+will|['\u2019]ll)?\s+(?:pay|cover)"
                    r"(?:\s+(?:for\s+(?:it|them|this|everything)|it|them|(?:the\s+)?(?:vendor|supplier|invoice|bill)))?"
                    r"(?:\s+directly)?\s*(?:[.!?;,)]|$)", re.IGNORECASE)
# The candidate is to part with money, whatever the sentence says about getting it back.
DEMAND = re.compile(r"\b(?:send|wire|transfer|deposit|remit|upfront|first)\b|"
                    r"\b(?:you|candidates?|applicants?)\b.{0,30}?\bpay(?:s|ing)?\b(?!\s+nothing)|"
                    r"(?<!\bwe )(?<!\bwill )\bpay(?:ing)?\s+(?:it\b|this\b|the\b|an?\b|your\b|[$\u20ac\u00a3\d])|"
                    r"\bpaid\s+by\s+(?:the\s+)?(?:candidate|applicant|you)\b", re.IGNORECASE)
AFTER_OFFER = re.compile(r"\b(?:after|once)\b.{0,30}?\b(?:offer|sign(?:ed|ing)?|accept(?:ed|ance)?|join(?:ed)?|hired)\b|"
                         r"\b(?:first\s+day|right[-\s]to[-\s]work\s+check\s+after)\b", re.IGNORECASE)

FREE_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "yahoo.com", "ymail.com",
             "aol.com", "icloud.com", "me.com", "proton.me", "protonmail.com", "gmx.com", "gmx.net", "mail.com",
             "yandex.com", "mail.ru", "zohomail.com", "zohomail.eu", "tutanota.com", "fastmail.com", "qq.com", "163.com", "rediffmail.com"}
FREE_FAMILIES = {"yahoo", "outlook", "hotmail", "live", "gmx", "yandex"}  # the same mailboxes under country domains
# Words a fake domain adds to a real company's name.
ADDED = re.compile(r"(?:careers?|jobs?|hr|recruit(?:ing|ment|er)?|talent|hiring|hire|team|staffing|work|apply|official|"
                   r"online|global|group|inc|llc|ltd|\d)+")
LEGAL = re.compile(r"[\s,]+(?:inc|llc|ltd|limited|gmbh|corp|corporation|plc|bv|ag)\.?$", re.IGNORECASE)

# Words a company often leaves out of its domain.
TRAILING = {"labs", "lab", "ai", "technologies", "tech", "software", "solutions", "systems", "digital", "studio",
            "studios", "group", "company", "co", "hq", "io", "app"}


def _sentences(text: str) -> list[str]:
    """Sentences, with a wrapped line joined to the one before it."""
    parts: list[str] = []
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*\u2022]|\d+[.)])\s)", text):
        parts.extend(re.split(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bMx\.)(?<!\bDr\.)(?<!\bMrs\.)\s+", " ".join(block.split())))
    return [p for p in parts if p]


def _excused(sign: str, sentence: str, m: re.Match) -> bool:
    """The sentence says this is not asked for, is paid for the candidate, or comes after an offer."""
    if WARNING.search(sentence):
        return True
    before = CLAUSE.split(sentence[:m.start()])[-1]
    if sign == "no_interview":  # the sign is itself a "no"
        return bool(NEGATION.search(before))
    denied = NEGATION.search(before) and not STILL_ASKED.search(before)
    if denied or NEGATION.search(m.group()) or NEGATED_AFTER.search(sentence[m.end():]):
        return True
    if sign == "upfront_fee":
        if not DEMAND.search(sentence):
            if REPAID_AFTER.search(sentence[m.end():]) or REPAID_BEFORE.search(sentence[:m.start()]):
                return True
            if m.re in BUYING and WE_PAY.search(sentence) and not PAID_BACK.search(sentence):
                return True
        start = max((t.end() for t in TURN.finditer(sentence) if t.end() <= m.start()), default=0)
        end = min((t.start() for t in TURN.finditer(sentence) if t.start() >= m.end()), default=len(sentence))
        return bool(COVERED.search(sentence[start:end])) and not PAID_BACK.search(sentence)
    return sign == "early_id_or_bank" and bool(AFTER_OFFER.search(sentence))


def _names(company: str) -> set[str]:
    """The ways a company's name may show up in its domain."""
    words = re.findall(r"[a-z0-9]+", LEGAL.sub("", (company or "").strip()).lower())
    short = list(words)
    while len(short) > 1 and short[-1] in TRAILING:
        short.pop()
    first = words[0] if words and len(words[0]) >= 5 else ""
    return {n for n in ("".join(words), "".join(short), first) if n}


def _imitates(label: str, name: str) -> bool:
    """A domain that is not the company's name but is made to look like it."""
    added = label.startswith(name) and ADDED.fullmatch(label[len(name):])
    added = added or label.endswith(name) and ADDED.fullmatch(label[:-len(name)])
    swapped = label.replace("0", "o").replace("1", "l").replace("rn", "m")
    return bool(added) or swapped == name.replace("rn", "m")


def _mismatch(sender: str, company: str) -> str:
    """The sender's address when it does not fit the company named, or ""."""
    address = re.search(r"[^\s<>\"',;]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})", sender or "")
    names = _names(company)
    if not address or not names:
        return ""
    domain = address[1].lower()
    if domain in FREE_MAIL:
        return address[0]
    labels = domain.split(".")
    second_level = len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in ("co", "com", "org", "net", "ac")
    label = labels[-3 if second_level else -2].replace("-", "")
    if label in names:
        return ""
    if label in FREE_FAMILIES:
        return address[0]
    return address[0] if any(_imitates(label, name) for name in names) else ""


def find(text: str, sender: str = "", company: str = "") -> list[dict]:
    """Each warning sign found: {"sign", "quote", "why"}, at most one of each sign."""
    text = (text or "").removeprefix("\ufeff").replace("\r\n", "\n")
    found: dict[str, str] = {}
    for sentence in _sentences(ASIDE.sub(" ", injection.HIDDEN_CHAR.sub("", text))):
        for sign, patterns in PATTERNS.items():
            if sign in found:
                continue
            for pattern in patterns:
                m = next((m for m in pattern.finditer(sentence) if not _excused(sign, sentence, m)), None)
                if m:
                    found[sign] = injection.snippet(sentence, m.start())
                    break
    address = _mismatch(sender, company)
    if address:
        found["name_mismatch"] = injection.show(f"{company} writing from {address}")
    for hit in injection.find(text):
        found.setdefault("instructions_to_ai", hit["quote"])
    return [{"sign": sign, "quote": quote, "why": WHY[sign]} for sign, quote in found.items()]


def describe(finding: dict) -> str:
    return f"{finding['sign']}: \"{finding['quote']}\" - {finding['why']}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Point out warning signs of a fake recruiter in a message.")
    ap.add_argument("--message", required=True, help="file with the message ('-' for stdin)")
    ap.add_argument("--from", dest="sender", default="", help="the sender's email address")
    ap.add_argument("--company", default="", help="the company the sender says they are from")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    utf8_output()
    try:
        text = sys.stdin.read() if args.message == "-" else Path(args.message).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    found = find(text, args.sender, args.company)
    if args.format == "json":
        print(json.dumps(found, indent=2, ensure_ascii=False))
    elif found:
        ui = Ui()
        print("\n".join(f"{ui.marker('warn')} {describe(f)}" for f in found))
    else:
        print("No known warning signs found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
