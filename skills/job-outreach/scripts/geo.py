"""Countries, regions and place names as job postings use them."""

from __future__ import annotations

import re


def _names(text: str) -> list[str]:
    return [n.strip() for n in text.split(",") if n.strip()]


CONTINENTS = {
    "Africa": _names(
        "Algeria, Angola, Benin, Botswana, Burkina Faso, Burundi, Cabo Verde, Cameroon, Central African Republic, "
        "Chad, Comoros, Congo, Democratic Republic of the Congo, Djibouti, Egypt, Equatorial Guinea, Eritrea, "
        "Eswatini, Ethiopia, Gabon, Gambia, Ghana, Guinea, Guinea-Bissau, Ivory Coast, Kenya, Lesotho, Liberia, "
        "Libya, Madagascar, Malawi, Mali, Mauritania, Mauritius, Morocco, Mozambique, Namibia, Niger, Nigeria, "
        "Rwanda, Sao Tome and Principe, Senegal, Seychelles, Sierra Leone, Somalia, South Africa, South Sudan, "
        "Sudan, Tanzania, Togo, Tunisia, Uganda, Zambia, Zimbabwe"),
    "Europe": _names(
        "Albania, Andorra, Austria, Belarus, Belgium, Bosnia and Herzegovina, Bulgaria, Croatia, Cyprus, Czechia, "
        "Denmark, Estonia, Finland, France, Germany, Greece, Hungary, Iceland, Ireland, Italy, Kosovo, Latvia, "
        "Liechtenstein, Lithuania, Luxembourg, Malta, Moldova, Monaco, Montenegro, Netherlands, North Macedonia, "
        "Norway, Poland, Portugal, Romania, Russia, San Marino, Serbia, Slovakia, Slovenia, Spain, Sweden, "
        "Switzerland, Ukraine, United Kingdom"),
    "Middle East": _names(
        "Bahrain, Iran, Iraq, Israel, Jordan, Kuwait, Lebanon, Oman, Palestine, Qatar, Saudi Arabia, Syria, "
        "Turkey, United Arab Emirates, Yemen"),
    "Asia": _names(
        "Afghanistan, Armenia, Azerbaijan, Bangladesh, Bhutan, Brunei, Cambodia, China, Georgia, Hong Kong, India, "
        "Indonesia, Japan, Kazakhstan, Kyrgyzstan, Laos, Malaysia, Maldives, Mongolia, Myanmar, Nepal, Pakistan, "
        "Philippines, Singapore, South Korea, Sri Lanka, Taiwan, Tajikistan, Thailand, Timor-Leste, Turkmenistan, "
        "Uzbekistan, Vietnam"),
    "Oceania": _names("Australia, Fiji, New Zealand, Papua New Guinea, Samoa, Solomon Islands, Tonga, Vanuatu"),
    "North America": _names("United States, Canada, Mexico"),
    "Latin America": _names(
        "Mexico, Guatemala, Belize, Honduras, El Salvador, Nicaragua, Costa Rica, Panama, Cuba, Dominican Republic, "
        "Haiti, Jamaica, Puerto Rico, Trinidad and Tobago, Bahamas, Barbados, Argentina, Bolivia, Brazil, Chile, "
        "Colombia, Ecuador, Paraguay, Peru, Uruguay, Venezuela, Guyana, Suriname"),
}
EU = _names(
    "Austria, Belgium, Bulgaria, Croatia, Cyprus, Czechia, Denmark, Estonia, Finland, France, Germany, Greece, "
    "Hungary, Ireland, Italy, Latvia, Lithuania, Luxembourg, Malta, Netherlands, Poland, Portugal, Romania, "
    "Slovakia, Slovenia, Spain, Sweden")
NORTH_AFRICA = _names("Algeria, Egypt, Libya, Morocco, Sudan, Tunisia")

REGIONS: dict[str, set[str]] = {
    "Africa": set(CONTINENTS["Africa"]),
    "Sub-Saharan Africa": set(CONTINENTS["Africa"]) - set(NORTH_AFRICA),
    "Europe": set(CONTINENTS["Europe"]),
    "EU": set(EU),
    "Middle East": set(CONTINENTS["Middle East"]),
    "MENA": set(CONTINENTS["Middle East"]) | set(NORTH_AFRICA),
    "EMEA": set(CONTINENTS["Europe"]) | set(CONTINENTS["Middle East"]) | set(CONTINENTS["Africa"]),
    "Asia": set(CONTINENTS["Asia"]),
    "APAC": set(CONTINENTS["Asia"]) | set(CONTINENTS["Oceania"]),
    "Oceania": set(CONTINENTS["Oceania"]),
    "North America": set(CONTINENTS["North America"]),
    "Latin America": set(CONTINENTS["Latin America"]),
    "Americas": set(CONTINENTS["North America"]) | set(CONTINENTS["Latin America"]),
    "DACH": {"Germany", "Austria", "Switzerland"},
    "Nordics": {"Denmark", "Finland", "Iceland", "Norway", "Sweden"},
    "Benelux": {"Belgium", "Netherlands", "Luxembourg"},
    "Worldwide": set(),  # special: everywhere
}

COUNTRIES = sorted({c for members in CONTINENTS.values() for c in members})
COUNTRIES_LOWER = {c.lower() for c in COUNTRIES}

# Lowercase alias -> canonical country or region name.
ALIASES = {
    "us": "United States", "u.s.": "United States", "u.s": "United States", "usa": "United States",
    "u.s.a.": "United States", "united states of america": "United States", "america": "United States",
    "uk": "United Kingdom", "u.k.": "United Kingdom", "great britain": "United Kingdom", "britain": "United Kingdom",
    "england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom",
    "northern ireland": "United Kingdom",
    "uae": "United Arab Emirates", "ksa": "Saudi Arabia", "czech republic": "Czechia", "holland": "Netherlands",
    "korea": "South Korea", "republic of korea": "South Korea", "cote d'ivoire": "Ivory Coast",
    "côte d'ivoire": "Ivory Coast", "drc": "Democratic Republic of the Congo", "cape verde": "Cabo Verde",
    "turkiye": "Turkey", "türkiye": "Turkey", "swaziland": "Eswatini", "burma": "Myanmar",
    "european union": "EU", "latam": "Latin America", "latin america": "Latin America",
    "south america": "Latin America", "central america": "Latin America", "the americas": "Americas",
    "apac": "APAC", "asia pacific": "APAC", "asia-pacific": "APAC", "emea": "EMEA", "mena": "MENA",
    "europe": "Europe", "africa": "Africa", "sub-saharan africa": "Sub-Saharan Africa", "middle east": "Middle East",
    "north america": "North America", "americas": "Americas", "asia": "Asia", "oceania": "Oceania",
    "anz": "Oceania", "dach": "DACH", "nordics": "Nordics", "nordic countries": "Nordics", "benelux": "Benelux",
    "worldwide": "Worldwide", "anywhere": "Worldwide", "global": "Worldwide", "globally": "Worldwide",
    "anywhere in the world": "Worldwide",
}

CITIES = {
    "United States": _names(
        "San Francisco, New York, New York City, NYC, Seattle, Austin, Boston, Chicago, Los Angeles, Denver, "
        "Atlanta, Washington DC, Washington D.C., Miami, Palo Alto, Mountain View, San Jose, San Diego, Portland, "
        "Philadelphia, Dallas, Houston, Salt Lake City, Pittsburgh, Raleigh, Nashville, Minneapolis, Phoenix, "
        "Bay Area, Silicon Valley, Menlo Park, Sunnyvale, Redmond, Brooklyn"),
    "Canada": _names("Toronto, Vancouver, Montreal, Ottawa, Calgary, Waterloo"),
    "United Kingdom": _names("London, Manchester, Edinburgh, Cambridge, Oxford, Bristol, Belfast, Glasgow"),
    "Ireland": _names("Dublin, Cork"), "Germany": _names("Berlin, Munich, Hamburg, Frankfurt, Cologne"),
    "France": _names("Paris, Lyon"), "Netherlands": _names("Amsterdam, Rotterdam, Utrecht"),
    "Spain": _names("Madrid, Barcelona, Valencia"), "Portugal": _names("Lisbon, Porto"),
    "Sweden": _names("Stockholm, Gothenburg"), "Denmark": _names("Copenhagen"), "Norway": _names("Oslo"),
    "Finland": _names("Helsinki"), "Switzerland": _names("Zurich, Zürich, Geneva"), "Poland": _names("Warsaw, Krakow"),
    "Czechia": _names("Prague"), "Austria": _names("Vienna"), "Italy": _names("Milan, Rome"),
    "Belgium": _names("Brussels"), "Greece": _names("Athens"), "Estonia": _names("Tallinn"), "Israel": _names("Tel Aviv, Jerusalem"),
    "United Arab Emirates": _names("Dubai, Abu Dhabi"), "Saudi Arabia": _names("Riyadh"),
    "India": _names("Bangalore, Bengaluru, Mumbai, Delhi, New Delhi, Hyderabad, Pune, Chennai, Gurgaon, Gurugram, Noida"),
    "Singapore": _names("Singapore"), "Japan": _names("Tokyo, Osaka"), "South Korea": _names("Seoul"),
    "China": _names("Beijing, Shanghai, Shenzhen"), "Hong Kong": _names("Hong Kong"), "Taiwan": _names("Taipei"),
    "Philippines": _names("Manila"), "Indonesia": _names("Jakarta"), "Vietnam": _names("Ho Chi Minh City, Hanoi"),
    "Australia": _names("Sydney, Melbourne, Brisbane, Perth"), "New Zealand": _names("Auckland, Wellington"),
    "Kenya": _names("Nairobi"), "Nigeria": _names("Lagos, Abuja"), "Egypt": _names("Cairo"),
    "South Africa": _names("Cape Town, Johannesburg"), "Rwanda": _names("Kigali"), "Ghana": _names("Accra"),
    "Ethiopia": _names("Addis Ababa"), "Brazil": _names("Sao Paulo, São Paulo, Rio de Janeiro"),
    "Mexico": _names("Mexico City, Guadalajara"), "Argentina": _names("Buenos Aires"), "Colombia": _names("Bogota, Bogotá, Medellin"),
}

US_STATES = _names(
    "AL, AK, AZ, AR, CA, CO, CT, FL, GA, HI, ID, IL, IN, IA, KS, KY, LA, ME, MD, MA, MI, MN, MS, MO, MT, NE, "
    "NV, NH, NJ, NM, NY, NC, ND, OH, OK, OR, PA, RI, SC, SD, TN, TX, UT, VT, VA, WA, WV, WI, WY, DC")
US_STATE_NAMES = _names(
    "Alabama, Alaska, Arizona, Arkansas, California, Colorado, Connecticut, Delaware, Florida, Hawaii, Idaho, "
    "Illinois, Indiana, Iowa, Kansas, Kentucky, Louisiana, Maine, Maryland, Massachusetts, Michigan, Minnesota, "
    "Mississippi, Missouri, Montana, Nebraska, Nevada, New Hampshire, New Jersey, New Mexico, North Carolina, "
    "North Dakota, Ohio, Oklahoma, Oregon, Pennsylvania, Rhode Island, South Carolina, South Dakota, Tennessee, "
    "Texas, Utah, Vermont, Virginia, West Virginia, Wisconsin, Wyoming")
# US state codes that are also the country code job boards print after a city: "Toronto, CA", "Pune, IN".
COUNTRY_CODES = {
    "AL": "Albania", "AR": "Argentina", "AZ": "Azerbaijan", "CA": "Canada", "CO": "Colombia", "GA": "Gabon", "ID": "Indonesia", "IL": "Israel", "IN": "India", "LA": "Laos", "MA": "Morocco", "MD": "Moldova",
    "ME": "Montenegro", "MN": "Mongolia", "MT": "Malta", "NE": "Niger", "PA": "Panama", "SC": "Seychelles",
    "SD": "Sudan", "TN": "Tunisia",
}
# Codes that mean the country unless the text points to the state or province, which has few cities.
COUNTRY_FIRST_CODES = {
    "DE": ("Germany", "United States"), "NL": ("Netherlands", "Canada"), "PE": ("Peru", "Canada"),
    "SK": ("Slovakia", "Canada"),
}
# Codes too common both ways to guess when the city is unknown: India or Indiana, Israel or Illinois.
UNSURE_CODES = {"IN", "IL"}
# Cities that settle a code above as the state or province. Alone they prove nothing: Dover is also in the UK.
STATE_CITIES = {
    "DE": _names("Wilmington, Dover, Newark, New Castle, Lewes, Middletown, Georgetown, Claymont, Hockessin"),
    "IN": _names("Indianapolis, Carmel, Fishers, Fort Wayne, Bloomington, South Bend, Evansville, Lafayette"),
    "IL": _names("Evanston, Naperville, Schaumburg, Oak Brook, Peoria, Springfield, Champaign, Urbana, Deerfield, "
                 "Lake Forest, Rosemont, Northbrook, Aurora, Bloomington, Joliet, Rockford, Moline"),
    "NL": _names("St. John's, St John's, Mount Pearl, Corner Brook, Gander"),
    "PE": _names("Charlottetown, Summerside"),
    "SK": _names("Saskatoon, Regina, Moose Jaw, Prince Albert"),
}
# Cities whose own region code looks like a US state: Western Australia, Tamil Nadu, Milano, Distrito Capital.
LOCAL_CODES = {"perth": "WA", "chennai": "TN", "milan": "MI", "bogota": "DC", "bogotá": "DC"}
# Codes also written alone for a city, so "London, NY" may be a list of two offices.
CITY_CODES = {"NY", "LA", "DC"}
CA_PROVINCES = _names("ON, BC, QC, AB, MB, NS, NB")
CA_PROVINCE_NAMES = _names(
    "Ontario, British Columbia, Quebec, Alberta, Manitoba, Nova Scotia, New Brunswick, Saskatchewan")


def _build_lookup() -> dict[str, str]:
    lookup = {c.lower(): c for c in COUNTRIES}
    lookup.update({r.lower(): r for r in REGIONS})
    lookup.update(ALIASES)
    for country, cities in CITIES.items():
        for city in cities:
            lookup.setdefault(city.lower(), country)
    for state in US_STATE_NAMES:
        lookup.setdefault(state.lower(), "United States")
    for province in CA_PROVINCE_NAMES:
        lookup.setdefault(province.lower(), "Canada")
    return lookup


LOOKUP = _build_lookup()
_NAMES_BY_LENGTH = sorted(LOOKUP, key=len, reverse=True)
_NAME_RE = re.compile(r"(?<![\w.])(" + "|".join(re.escape(n) for n in _NAMES_BY_LENGTH) + r")(?![\w])", re.IGNORECASE)
# Short uppercase codes only count when written in capitals ("US", not "us" the pronoun).
_CASE_SENSITIVE = {"us", "u.s", "uk", "uae", "ksa", "eu", "drc", "anz", "apac", "emea", "mena", "latam", "dach", "usa"}
# One or more names: "US", "the US or Canada".
_ONE_NAME = r"(?:" + "|".join(re.escape(n) for n in _NAMES_BY_LENGTH) + r")(?![\w])"
NAME_LIST = _ONE_NAME + r"(?:(?:\s*[,/]\s*|\s+(?:or|and)\s+)(?:the\s+)?" + _ONE_NAME + r")*"
_WHOLE_LIST_RE = re.compile(NAME_LIST, re.IGNORECASE)
_TITLE_BRACKET_RE = re.compile(r"[(\[]([^()\[\]]*)[)\]]")
_TITLE_DASH_RE = re.compile(r"\s+[-\u2013\u2014|]\s+")
_TITLE_REMOTE_RE = re.compile(r"(?<![\w.])(?:remote[\s,:-]+(?P<after>" + _ONE_NAME + r")|(?P<before>" + _ONE_NAME + r")[\s-]+remote\b)",
                              re.IGNORECASE)
_TITLE_FILLER_RE = re.compile(r"\b(?:fully|remote|only|based)\b", re.IGNORECASE)
_ANYWHERE_IN_RE = re.compile(r"\banywhere\s+(?:in|within|across)\s+(?:the\s+)?(?=(?P<place>" + _ONE_NAME + r"))", re.IGNORECASE)
_PART_RE = re.compile(r"[;|/\n]")  # between separate locations in one field
_STATE_RE = re.compile(r",\s*(" + "|".join(US_STATES) + r")\b")
_PROVINCE_RE = re.compile(r",\s*(" + "|".join(CA_PROVINCES) + r")\b")
_REGION_NAME_RE = re.compile(r",\s*(?:" + "|".join(US_STATE_NAMES + CA_PROVINCE_NAMES) + r")\b", re.IGNORECASE)
_CITY_KEYS = {city.lower() for cities in CITIES.values() for city in cities} - {c.lower() for c in COUNTRIES}
_COUNTRY_FIRST_RE = re.compile(r",\s*(" + "|".join(COUNTRY_FIRST_CODES) + r")\b")
_UNSURE_RE = re.compile(r",\s*(" + "|".join(sorted(UNSURE_CODES)) + r")\b")
# The country or a zip code right after the code: "Gander, NL, Canada", "Lewes, DE 19958".
_CANADA_AFTER_RE = re.compile(r",\s*(?:NL|PE|SK)\s*,\s*(?:Canada|CAN|CA)\b")
_US_AFTER_RE = re.compile(r",\s*(?:DE(?:\s+19[7-9]\d\d\b|\s*,\s*(?:USA?|United States)\b)|(?:IN|IL)\s+\d{5}\b)")
_STATE_CODE_END_RE = {
    "United States": re.compile(r"\b(?:" + "|".join([*US_STATES, "DE"]) + r")$"),
    "Canada": re.compile(r"\b(?:" + "|".join([*CA_PROVINCES, "NL", "PE", "SK"]) + r")$"),
}
_CAN_RE = re.compile(r"[,(]\s*CAN\b")  # "Ontario, CAN"; a bare "CAN" is too often just the word


def _names_region(text: str, code_re: re.Pattern[str]) -> bool:
    """True if a ", XX" code is a state or province, not the code of a place already named beside it."""
    for part in _PART_RE.split(text):
        for m in code_re.finditer(part):
            code, before = m.group(1), part[:m.start()]
            if any(code == local and before.lower().endswith(city) for city, local in LOCAL_CODES.items()):
                continue
            country = COUNTRY_CODES.get(code)
            if country is None:
                return True
            named_next = part[m.end():].lstrip(" ,").startswith(country)  # "Kochi, IN, India"
            if not named_next and country not in find_places(before):
                return True
    return False


def _is_state(code: str, before: str, home: str) -> bool:
    """True if the words just before a code show it is a state or province of home: "Dover, DE", "CO, DE"."""
    last = before.rsplit(",", 1)[-1].strip().replace("’", "'")
    if any(last.lower().endswith(city.lower()) for city in STATE_CITIES[code]):
        return True
    return bool(_STATE_CODE_END_RE[home].search(last)) or home in find_places(last)


def _is_namesake(city: str, after: str) -> bool:
    """True if the state or province after a city puts it in another country: "Cambridge, MA", "London, Ontario"."""
    if _REGION_NAME_RE.match(after):
        return True
    m = _STATE_RE.match(after) or _PROVINCE_RE.match(after)
    if not m:
        return False
    code = m.group(1)
    return code not in CITY_CODES and LOCAL_CODES.get(city) != code and COUNTRY_CODES.get(code) != LOOKUP[city]


def drop_anywhere_in(text: str) -> str:
    """"Anywhere in the US" is the US, not anywhere: take the "anywhere in" off a named place."""
    return _ANYWHERE_IN_RE.sub(lambda m: "" if find_places(m.group("place")) else m.group(0), text)


def find_places(text: str) -> set[str]:
    """Canonical countries and regions named in text."""
    text = _US_AFTER_RE.sub(", United States", _CANADA_AFTER_RE.sub(", Canada", drop_anywhere_in(text or "")))
    places = set()
    for m in _NAME_RE.finditer(text):
        word = m.group(1)
        key = word.lower()
        if key in _CASE_SENSITIVE and word != word.upper():
            continue
        if key == "america" and re.search(r"\b(?:north|south|latin|central)\s+$", text[:m.start()], re.IGNORECASE):
            continue
        if key in _CITY_KEYS and _is_namesake(key, text[m.end():]):
            continue  # the state or province is counted below
        places.add(LOOKUP[key])
    if _CAN_RE.search(text):
        places.add("Canada")
    if _names_region(text, _STATE_RE):
        places.add("United States")
    if _names_region(text, _PROVINCE_RE):
        places.add("Canada")
    for part in _PART_RE.split(text):
        for m in _COUNTRY_FIRST_RE.finditer(part):
            country, home = COUNTRY_FIRST_CODES[m.group(1)]
            places.add(home if _is_state(m.group(1), part[:m.start()], home) else country)
    return places


def read_location(text: str) -> tuple[set[str], set[str]]:
    """Places a location field names for certain, and the possible meanings of an unclear code ("Kochi, IN")."""
    text = _US_AFTER_RE.sub(", United States", drop_anywhere_in(text or ""))
    unsure: set[str] = set()
    clear = []
    for part in _PART_RE.split(text):
        rest = part
        for m in _UNSURE_RE.finditer(part):
            code, before = m.group(1), part[:m.start()]
            meanings = {COUNTRY_CODES[code], "United States"}
            if find_places(before) or _is_state(code, before, "United States") or meanings & find_places(part[m.end():]):
                continue
            unsure |= meanings
            rest = rest.replace(m.group(0), "", 1)
        clear.append(rest)
    return find_places("; ".join(clear)), unsure


def names_country(text: str) -> bool:
    """True if a country is written by name, not only implied by a city, state or province."""
    states = {s.lower() for s in US_STATE_NAMES + CA_PROVINCE_NAMES}
    for m in _NAME_RE.finditer(text):
        key = m.group(1).lower()
        if key in _CASE_SENSITIVE and m.group(1) != m.group(1).upper():
            continue
        if LOOKUP[key] in COUNTRIES and key not in _CITY_KEYS and (key in COUNTRIES_LOWER or key not in states):
            return True
    return False


def title_places(title: str) -> set[str]:
    """Hiring places a job title states: "(US)", "[EU]", "- LATAM", "Remote US". Other words are not read."""
    parts = _TITLE_BRACKET_RE.findall(title) + _TITLE_DASH_RE.split(_TITLE_BRACKET_RE.sub(" ", title))[1:]
    parts += [m.group("after") or m.group("before") for m in _TITLE_REMOTE_RE.finditer(title)]
    found: set[str] = set()
    for part in parts:
        bare = _TITLE_FILLER_RE.sub(" ", part).replace("&", "/").strip(" ,:-\u2013\u2014")
        if _WHOLE_LIST_RE.fullmatch(bare):  # the whole part is places, not "US Payments"
            found |= find_places(bare)
    return found - {"Worldwide"}


def canonical_country(name: str) -> str | None:
    found = find_places(name)
    countries = [p for p in found if p in COUNTRIES]
    return countries[0] if len(countries) == 1 else None


def covers(places: set[str], country: str) -> bool:
    """True if the country is one of the places or inside one of the regions."""
    for place in places:
        if place == "Worldwide" or place == country:
            return True
        if country in REGIONS.get(place, ()):
            return True
    return False


SHORT = {"United States": "US", "United Kingdom": "UK", "United Arab Emirates": "UAE"}


def short(place: str) -> str:
    return SHORT.get(place, place)


def describe(places: set[str]) -> str:
    """Short, readable list for a verdict reason: regions first, common short names."""
    order = sorted(places, key=lambda p: (p not in REGIONS, p))
    return ", ".join(map(short, order)) if order else "not stated"
