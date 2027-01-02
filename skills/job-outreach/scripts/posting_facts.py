"""What a posting's text says about where it hires and whether it sponsors visas."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import geo
from time_zones import TZ_ABBR

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
PLACE = r"(?P<place>[^.;:!?\n]{2,90})"

# Words showing a sentence is about where the person works, not where a product or its customers are.
ABOUT_HIRING = (r"(?<!-)\b(?:hir(?:e|es|ing)|employ(?:s|ing)?|candidates?|applicants?|apply|based|located|living|reside|residing|"
                r"work(?:ing)?|remote(?:ly)?|role|position|job|location|(?:you|can|may)\s+(?:be|live)|join(?:\s+us)?\s+from)\b")
# The start of such a phrase: it opens the sentence, or follows one of those words closely.
HIRING_LEAD = r"(?:^\W*|" + ABOUT_HIRING + r"[^.\n]{0,40}?)"
# A line asking the candidate to live somewhere ("Based in Athens and able to ..."). What follows the
# place is limited, so a company describing itself ("Based in Berlin, we build ...") does not match.
RESIDENCY = re.compile(
    r"^\W*(?i:(?:you\s+are|you['’]re|must\s+be|be|location:)\s+)?(?i:based|located|living|residing|resident)\s+"
    r"(?i:in\s+or\s+near|in|near)\s+(?i:the\s+)?(?P<place>[A-Z][\w.'’-]*(?:[ -][A-Z][\w.'’-]*){0,2}(?:,\s*[A-Z][\w.]+)?)"
    r"\s*(?=$|[.;(]|,?\s+(?i:and\s+(?:able|available|willing|can|comfortable))\b)")

RESTRICT = [  # sentences that limit where the candidate must be
    re.compile(r"\b(?:must|need to|needs to|required to|should|have to)\s+(?:be\s+)?(?:currently\s+)?"
               r"(?:based|located|living|reside|residing|live|be in)\s+(?:in|within|out of)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"\b(?:open|available|limited|restricted)\s+(?:only\s+)?to\s+(?:candidates|applicants|residents|people|"
               r"those|individuals|employees)?\s*(?:who\s+(?:are|live)\s+)?(?:currently\s+)?(?:based\s+|located\s+|residing\s+)?"
               r"(?:in|from|of)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"\b(?:can|are able to|will)\s+only\s+(?:hire|employ|consider|accept)\s+(?:applications\s+|candidates\s+|"
               r"people\s+|employees\s+|applicants\s+)?(?:from|in|who are based in|based in|located in)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"\bonly\s+(?:accepting|considering|hiring)\s+(?:applications\s+|candidates\s+|applicants\s+)?"
               r"(?:from|in|based in|located in)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"\b(?:this|the)\s+(?:role|position|job|opportunity)\s+is\s+(?:a\s+)?(?:fully\s+)?(?:remote\s+)?"
               r"(?:role\s+|position\s+)?(?:based\s+)?(?:in|within|for candidates in)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"(?P<place>\b(?:US|U\.S\.|USA|United States|Canada|UK|United Kingdom|EU|Europe|EMEA|North America|"
               r"LATAM|APAC|Americas)\b)[- ](?:only|based only|residents only)\b"),
    re.compile(HIRING_LEAD + r"\banywhere\s+(?:in|within|across)\s+(?:the\s+)?(?P<place>" + geo.NAME_LIST + r")", re.IGNORECASE),
]
AUTHORIZATION = [
    re.compile(r"\b(?:must|need to|needs to|required to|should)\s+(?:be\s+)?(?:legally\s+)?(?:authori[sz]ed|eligible|"
               r"permitted|legally\s+able)\s+to\s+(?:legally\s+)?work\s+(?:in|for)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    # Plain "able to work in" is often about skills or hours, so the place has to follow at once.
    re.compile(r"\bable\s+to\s+(?:legally\s+work\s+in|work\s+for\s+(?:any|an?)\s+(?:\w+\s+)?employer\s+in|"
               r"work\s+in(?=\s+(?:the\s+)?" + geo.NAME_LIST + r")(?!\s+(?:\S+\s+){1,4}(?:hours?|times?|time[- ]?zones?|shifts?|markets?)\b))"
               r"\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"\b(?:work|employment)\s+authori[sz]ation\s+(?:in|for)\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
    re.compile(r"\b(?:legally\s+)?authori[sz]ed\s+to\s+work\s+in\s+(?:the\s+)?" + PLACE, re.IGNORECASE),
]
US_PERSON = re.compile(r"\b(?:U\.?S\.?|United States)\s+(?:(?:citizen(?:ship)?|person)s?\b|"
                       r"nationals?\b(?!\s+(?:holiday|team|average|market|brand|campaign|security|chain|retail|news|network|park|"
                       r"carrier|account|sales|office|health|standard|survey|media|press|bank|championship|lab|league|institut)))|"
                       r"\bsecurity clearance\b|"
                       r"\b(?:secret|top secret|TS/SCI)\s+clearance\b|\bgreen card\b|\bITAR\b", re.IGNORECASE)
# Wording that names citizenship or green cards without requiring them.
US_PERSON_WELCOME = re.compile(r"\bgreen\s+cards?\s+(?:sponsorship|support|applications?|process(?:ing)?)\b|"
                               r"\bsponsor\w*\b[^.\n]{0,40}\bgreen\s+cards?\b|"
                               r"\b(?:U\.?S\.?\s+)?citizens?\s+(?:and|or)\s+non[- ]?citizens?\b", re.IGNORECASE)
NO_SPONSOR = re.compile(r"\b(?:unable|not able|cannot|can't|can not|do not|don't|does not|doesn't|will not|won't|not)\s+"
                        r"(?:to\s+)?(?:currently\s+)?(?:be\s+able\s+to\s+)?(?:provide|offer|sponsor|support)\b[^.\n]{0,50}"
                        r"\b(?:visa|sponsorship|work permits?|immigration)|\bno\s+(?:visa\s+)?sponsorship\b|"
                        r"\bwithout\s+(?:the\s+need\s+for\s+)?(?:current\s+or\s+future\s+|future\s+)?(?:visa\s+|employment\s+)?"
                        r"sponsorship\b|\bsponsorship\s+(?:is\s+)?not\s+(?:available|provided|offered)\b", re.IGNORECASE)
SPONSOR = re.compile(r"\b(?:visa|green\s+card)\s+sponsorship\b|\bsponsor(?:ship)?\s+(?:is\s+)?(?:available|provided|offered|possible)\b|"
                     r"\bwe\s+(?:will\s+|can\s+|do\s+)?sponsor\b|\bsponsor\s+(?:your\s+|work\s+)?visas?\b|"
                     r"\brelocation\s+(?:support|assistance|package|help|bonus|stipend)\b|\bhelp\s+(?:you\s+)?relocate\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(?:no|not|unable|cannot|without)\b|\b\w+n['’]t\b", re.IGNORECASE)
# "we sponsor, but not for every role": sponsorship is possible, not guaranteed.
HEDGE = re.compile(r"\bevery\s+(?:role|position|candidate)\b|\ball\s+(?:roles|positions|candidates)\b|"
                   r"\bcase[- ]by[- ]case\b|\bin\s+some\s+cases\b|\bcertain\s+(?:roles|positions)\b|"
                   r"\bnot\s+(?:always|guaranteed)\b|\bmay\s+not\s+be\s+able\b", re.IGNORECASE)
# "Unable to sponsor for all roles" can mean none of them or not every one.
ALL_ROLES = re.compile(r"\ball\s+(?:roles|positions|candidates)\b", re.IGNORECASE)
# "You do not need to be based in the US", "US citizenship is not required": the rule does not apply.
NOT_BEFORE = re.compile(r"(?:\b(?:not|never)|n['\u2019]t)\s+(?:currently\s+|actually\s+)?"
                        r"(?:(?:need|have|required)\s+(?:to\s+be\s+)?(?:legally\s+)?)?$", re.IGNORECASE)
NOT_AFTER = re.compile(r"^[^.,;]*?\b(?:(?:is|are)\s+not|isn['\u2019]t|aren['\u2019]t|not)\s+(?:\w+ly\s+)?"
                       r"(?:required|needed|necessary|mandatory|a\s+(?:must|requirement))\b", re.IGNORECASE)
# "Our customers must be based in the US": a rule for someone else.
OTHERS = re.compile(r"\b(?:customer|client|user|vendor|supplier|partner|merchant|patient|guest|member)s?\s+(?:who\s+|that\s+)?$",
                    re.IGNORECASE)
PAY_SENTENCE = re.compile(r"\b(?:salary|compensation|pay\s+range|base\s+pay|pay\s+transparency|OTE)\b", re.IGNORECASE)
HYBRID = re.compile(r"\bhybrid\b|\bin[- ]office\b|\bon[- ]?site\b", re.IGNORECASE)
# Only phrases about where they hire. "Globally distributed team" describes the team, not hiring.
WORLDWIDE = re.compile(r"\bwork\s+from\s+anywhere\b|" + HIRING_LEAD + r"\banywhere\s+in\s+the\s+world\b|\bremote[- ]?\(?\s*(?:worldwide|global|"
                       r"anywhere)\b|\b(?:hire|hiring|employ|candidates?|applicants?)\b[^.\n]{0,30}\b(?:worldwide|globally|"
                       r"anywhere)\b|\bfrom\s+any\s+country\b|\bopen\s+(?:worldwide|globally)\b", re.IGNORECASE)
REMOTE_WORD = re.compile(r"\bremote\b|\bdistributed\b|\bwork from home\b", re.IGNORECASE)


def place_list(sentence: str, m: re.Match[str]) -> set[str]:
    """Places named in the matched phrase, or after it ("...the following countries: UK, Germany")."""
    places = geo.find_places(m.group("place"))
    return places or geo.find_places(sentence[m.end("place"):])


def applies(rx: re.Pattern[str], sentence: str) -> re.Match[str] | None:
    """The first match that states a rule for the candidate: not denied, and not about customers."""
    for m in rx.finditer(sentence):
        before = sentence[:m.start()]
        if not (NOT_BEFORE.search(before) or OTHERS.search(before) or NOT_AFTER.search(sentence[m.start():])):
            return m
    return None


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_SPLIT.split(text or "") if s.strip()]


def authorization_places(sentence: str) -> list[set[str]]:
    """Places the sentence says the candidate must already be authorized to work in, per phrase."""
    found = [place_list(sentence, m) for rx in AUTHORIZATION if (m := applies(rx, sentence))]
    return [places - {"Worldwide"} for places in found if places - {"Worldwide"}]


def requires_us_person(sentence: str) -> bool:
    required = US_PERSON_WELCOME.sub(" ", sentence)
    return any(not NEGATION.search(required[:m.start()][-25:]) and not NOT_AFTER.search(required[m.end():])
               for m in US_PERSON.finditer(required))


@dataclass
class PostingFacts:
    """Collected sentence by sentence; each quote is the sentence a fact rests on."""
    location_names_country: bool = False
    allowed: set[str] = field(default_factory=set)  # where candidates must be, if the text says
    allowed_quote: str = ""
    residency: str = ""  # a place the candidate must live in that is not a known country or region
    residency_quote: str = ""
    worldwide_quote: str = ""
    sponsors: bool | None = None
    sponsor_quote: str = ""
    case_by_case: bool = False
    may_not_sponsor_quote: str = ""

    def read(self, sentence: str) -> None:
        self._read_places(sentence)
        self._read_sponsorship(sentence)

    def _read_places(self, sentence: str) -> None:
        if not PAY_SENTENCE.search(sentence):  # pay ranges say who the pay applies to, not who can apply
            for rx in RESTRICT:
                m = applies(rx, sentence)
                places = place_list(sentence, m) if m else set()
                if places:
                    self.allowed |= places
                    self.allowed_quote = self.allowed_quote or sentence
            self._read_residency(sentence)
        if WORLDWIDE.search(geo.drop_anywhere_in(sentence)) and not NEGATION.search(sentence) and not self.location_names_country:
            self.worldwide_quote = self.worldwide_quote or sentence

    def _read_residency(self, sentence: str) -> None:
        m = RESIDENCY.search(sentence)
        if not m or m.group("place").lower() in TZ_ABBR:
            return
        places = geo.find_places(m.group("place"))
        if places:
            self.allowed |= places
            self.allowed_quote = self.allowed_quote or sentence
        elif not self.residency:
            self.residency, self.residency_quote = m.group("place").rstrip("."), sentence

    def _read_sponsorship(self, sentence: str) -> None:
        refused = NO_SPONSOR.search(sentence)
        if self.sponsors is None and refused and ALL_ROLES.search(sentence):
            self.may_not_sponsor_quote = sentence
        elif HEDGE.search(sentence) and re.search(r"sponsor|visa", sentence, re.IGNORECASE):
            self.case_by_case = True
            if self.sponsors is not False:  # quote the hedge: it is the part the candidate needs to see
                self.sponsors, self.sponsor_quote = True, sentence
        elif refused:
            self.sponsors, self.sponsor_quote = False, sentence
        elif SPONSOR.search(sentence) and self.sponsors is not False and not NEGATION.search(sentence):
            self.sponsors, self.sponsor_quote = True, sentence
