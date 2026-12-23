"""Countries, regions and place names as job postings use them. Standard library only.

find_places(text) returns the countries and regions a piece of text names, for example
"San Francisco, CA | London" -> {"United States", "United Kingdom"} and "Remote (EMEA)" -> {"EMEA"}.
covers(places, country) says whether a country is inside any of those places.
"""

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
    "Belgium": _names("Brussels"), "Estonia": _names("Tallinn"), "Israel": _names("Tel Aviv, Jerusalem"),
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
    "AL, AK, AZ, AR, CA, CO, CT, DE, FL, GA, HI, ID, IL, IN, IA, KS, KY, LA, ME, MD, MA, MI, MN, MS, MO, MT, NE, "
    "NV, NH, NJ, NM, NY, NC, ND, OH, OK, OR, PA, RI, SC, SD, TN, TX, UT, VT, VA, WA, WV, WI, WY, DC")
US_STATE_NAMES = _names(
    "Alabama, Alaska, Arizona, Arkansas, California, Colorado, Connecticut, Delaware, Florida, Hawaii, Idaho, "
    "Illinois, Indiana, Iowa, Kansas, Kentucky, Louisiana, Maine, Maryland, Massachusetts, Michigan, Minnesota, "
    "Mississippi, Missouri, Montana, Nebraska, Nevada, New Hampshire, New Jersey, New Mexico, North Carolina, "
    "North Dakota, Ohio, Oklahoma, Oregon, Pennsylvania, Rhode Island, South Carolina, South Dakota, Tennessee, "
    "Texas, Utah, Vermont, Virginia, West Virginia, Wisconsin, Wyoming")
# US state codes that are also the country code job boards print after a city: "Berlin, DE", "Toronto, CA".
COUNTRY_CODES = {
    "AL": "Albania", "AR": "Argentina", "AZ": "Azerbaijan", "CA": "Canada", "CO": "Colombia", "DE": "Germany",
    "GA": "Gabon", "ID": "Indonesia", "IL": "Israel", "IN": "India", "LA": "Laos", "MA": "Morocco", "MD": "Moldova",
    "ME": "Montenegro", "MN": "Mongolia", "MT": "Malta", "NE": "Niger", "PA": "Panama", "SC": "Seychelles",
    "SD": "Sudan", "TN": "Tunisia",
}
CA_PROVINCES = _names("ON, BC, QC, AB, MB, NS, NB, NL, PE, SK")


def _build_lookup() -> dict[str, str]:
    lookup = {c.lower(): c for c in COUNTRIES}
    lookup.update({r.lower(): r for r in REGIONS})
    lookup.update(ALIASES)
    for country, cities in CITIES.items():
        for city in cities:
            lookup.setdefault(city.lower(), country)
    for state in US_STATE_NAMES:
        lookup.setdefault(state.lower(), "United States")
    return lookup


LOOKUP = _build_lookup()
_NAMES_BY_LENGTH = sorted(LOOKUP, key=len, reverse=True)
_NAME_RE = re.compile(r"(?<![\w.])(" + "|".join(re.escape(n) for n in _NAMES_BY_LENGTH) + r")(?![\w])", re.IGNORECASE)
# Short uppercase codes only count when written in capitals ("US", not "us" the pronoun).
_CASE_SENSITIVE = {"us", "u.s", "uk", "uae", "ksa", "eu", "drc", "anz", "apac", "emea", "mena", "latam", "dach", "usa"}
_STATE_RE = re.compile(r",\s*(" + "|".join(US_STATES) + r")\b")
_PROVINCE_RE = re.compile(r",\s*(" + "|".join(CA_PROVINCES) + r")\b")
_CAN_RE = re.compile(r"[,(]\s*CAN\b")  # "Ontario, CAN"; a bare "CAN" is too often just the word


def _names_us_state(text: str) -> bool:
    """True if a ", XX" code is a US state rather than the code of a country already named beside it."""
    for part in re.split(r"[;|/\n]", text):
        for m in _STATE_RE.finditer(part):
            country = COUNTRY_CODES.get(m.group(1))
            if country is None or country not in find_places(part[:m.start()]):
                return True
    return False


def find_places(text: str) -> set[str]:
    """Canonical countries and regions named in text."""
    places = set()
    for m in _NAME_RE.finditer(text or ""):
        word = m.group(1)
        key = word.lower()
        if key in _CASE_SENSITIVE and word != word.upper():
            continue
        if key == "america" and re.search(r"\b(?:north|south|latin|central)\s+$", text[:m.start()], re.IGNORECASE):
            continue
        places.add(LOOKUP[key])
    if _CAN_RE.search(text or ""):
        places.add("Canada")
    if _names_us_state(text or ""):
        places.add("United States")
    if _PROVINCE_RE.search(text or ""):
        places.add("Canada")
    return places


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


def describe(places: set[str]) -> str:
    """Short, readable list for a verdict reason: regions first, common short names."""
    order = sorted(places, key=lambda p: (p not in REGIONS, p))
    return ", ".join(SHORT.get(p, p) for p in order) if order else "not stated"
