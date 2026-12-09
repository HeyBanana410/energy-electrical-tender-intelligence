import re
import unicodedata
from collections.abc import Iterable

RULES = {
    "solar_bess": (
        ("solar", "photovoltaic", "photovoltaics", "BESS", "battery energy storage",
         "battery storage", "photovoltaïque", "fotovoltaica", "fotovoltaico", "fotovoltaik"),
        ("0933", "3144"),
    ),
    "electrical_equipment": (
        ("transformer", "transformers", "switchgear", "substation", "substations",
         "HV cable", "HV cables", "high voltage", "grid connection", "M&E",
         "transformateur", "transformatoren", "Schaltanlage", "Umspannwerk"),
        ("311", "312", "313", "4531"),
    ),
}

# For equally strong matches, prioritize dedicated equipment over shared grid and PV work.
SUB_CATEGORY_RULES = {
    "BESS": (
        ("BESS", "battery energy storage", "battery storage", "Batteriespeicher",
         "stockage par batteries", "almacenamiento en baterías"),
        ("3143", "3144"),
    ),
    "EV Charging": (
        ("EV charging", "EV charger", "EV chargers", "electric vehicle charging",
         "charging stations for electric vehicles", "Elektrofahrzeug Ladestation",
         "recharge de véhicules électriques", "recarga de vehículos eléctricos"),
        ("31158000", "31158100", "31681500"),
    ),
    "Substation & Transformer": (
        ("substation", "substations", "transformer", "transformers", "switchgear",
         "Umspannwerk", "Transformator", "Transformatoren", "Schaltanlage",
         "transformateur", "subestación", "sottostazione"),
        ("3117", "31214", "45232220", "45232221", "45317200"),
    ),
    "HV Cables & Grid": (
        ("HV cable", "HV cables", "high voltage cable", "high voltage cables",
         "grid connection", "power transmission line", "power transmission lines",
         "Hochspannungskabel", "Netzanschluss", "câbles haute tension"),
        ("31321", "45231400", "45232200", "45232210", "45315400"),
    ),
    "Solar PV": (
        ("PV", "photovoltaic", "photovoltaics", "solar panel", "solar panels",
         "solar farm", "solar installation", "photovoltaïque", "fotovoltaica",
         "fotovoltaico", "fotovoltaik", "Photovoltaikanlage"),
        ("09330000", "09331200", "09332000", "45261215"),
    ),
}
OTHER_ENERGY = "Other Energy"
SUB_CATEGORIES = (*SUB_CATEGORY_RULES, OTHER_ENERGY)


def cpv_code(value: str) -> str | None:
    match = re.fullmatch(r"(\d{8})(?:-\d)?", value.strip(), flags=re.ASCII)
    return match[1] if match else None


def words(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=\w)\s*&\s*(?=\w)", " and ", text)
    return " ".join(re.findall(r"[^\W_]+", text))


def matches_terms(corpus: list[str], terms: Iterable[str]) -> bool:
    phrases = [f" {phrase} " for term in terms if (phrase := words(term))]
    return any(phrase in text for phrase in phrases for text in corpus)


def categorize(texts: Iterable[str], codes: Iterable[str], category: str,
               keywords: tuple[str, ...]) -> str | None:
    corpus = [f" {words(text)} " for text in texts]

    custom = matches_terms(corpus, keywords)
    categories = RULES if category == "all" else (category,)
    # Specific wording takes precedence over a broad CPV family.
    for tag in categories:
        if matches_terms(corpus, RULES[tag][0]):
            return tag
    for tag in categories:
        if any(code.startswith(RULES[tag][1]) for code in codes):
            return tag
    return "custom" if custom else None


def classify_sub_category(title: str, texts: Iterable[str], codes: Iterable[str]) -> str:
    # The title identifies the primary scope when the description lists ancillary equipment.
    for corpus in ([f" {words(title)} "], [f" {words(text)} " for text in texts]):
        for label, (terms, _) in SUB_CATEGORY_RULES.items():
            if matches_terms(corpus, terms):
                return label
    codes = tuple(codes)
    for label, (_, prefixes) in SUB_CATEGORY_RULES.items():
        if any(code.startswith(prefixes) for code in codes):
            return label
    return OTHER_ENERGY
