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


def cpv_code(value: str) -> str | None:
    match = re.fullmatch(r"(\d{8})(?:-\d)?", value.strip(), flags=re.ASCII)
    return match[1] if match else None


def words(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=\w)\s*&\s*(?=\w)", " and ", text)
    return " ".join(re.findall(r"[^\W_]+", text))


def categorize(texts: Iterable[str], codes: Iterable[str], category: str,
               keywords: tuple[str, ...]) -> str | None:
    corpus = [f" {words(text)} " for text in texts]

    def matches(terms: Iterable[str]) -> bool:
        phrases = [f" {phrase} " for term in terms if (phrase := words(term))]
        return any(phrase in text for phrase in phrases for text in corpus)

    custom = matches(keywords)
    categories = RULES if category == "all" else (category,)
    # Specific wording takes precedence over a broad CPV family.
    for tag in categories:
        if matches(RULES[tag][0]):
            return tag
    for tag in categories:
        if any(code.startswith(RULES[tag][1]) for code in codes):
            return tag
    return "custom" if custom else None
