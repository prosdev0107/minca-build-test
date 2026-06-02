import re
from datetime import datetime

USD_TO_MXN_RATE = 17.5
YEAR_MIN = 1980
YEAR_MAX = 2027

VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
YEAR_EXACT_PATTERN = re.compile(r"^(19|20)\d{2}$")
YEAR_FLOAT_PATTERN = re.compile(r"^(19|20)\d{2}\.0+$")
YEAR_SHORT_PATTERN = re.compile(r"^['']?(\d{2})$")
CURRENCY_PATTERN = re.compile(r"[^\d.]+")


def normalize_vin(raw: str | None) -> tuple[str | None, list[str]]:
    if raw is None or not raw.strip():
        return None, []

    warnings: list[str] = []
    value = re.sub(r"\s+", "", raw.strip().upper())
    if len(value) != 17 or not VIN_PATTERN.match(value):
        warnings.append("invalid_vin")
        return None, warnings

    return value, warnings


def normalize_plate(raw: str | None) -> tuple[str | None, list[str]]:
    if raw is None or not raw.strip():
        return None, []

    value = re.sub(r"[\s-]+", "", raw.strip().upper())
    return value or None, []


def normalize_brand(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    return raw.strip().upper()


def normalize_model(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    return raw.strip()


def normalize_year(raw: str | None) -> tuple[int | None, list[str]]:
    if raw is None or not str(raw).strip():
        return None, []

    text = str(raw).strip()
    warnings: list[str] = []

    if YEAR_EXACT_PATTERN.match(text):
        year = int(text)
    elif YEAR_FLOAT_PATTERN.match(text):
        year = int(float(text))
        warnings.append("year_inferred")
    elif len(text) >= 10 and text[4] == "-":
        try:
            year = datetime.strptime(text[:10], "%Y-%m-%d").year
            warnings.append("year_inferred")
        except ValueError:
            return None, warnings
    else:
        short_match = YEAR_SHORT_PATTERN.match(text)
        if short_match:
            year = 2000 + int(short_match.group(1))
            warnings.append("year_inferred")
        else:
            try:
                numeric = int(float(text))
                if YEAR_MIN <= numeric <= YEAR_MAX:
                    year = numeric
                    warnings.append("year_inferred")
                else:
                    return None, warnings
            except ValueError:
                return None, warnings

    if year < YEAR_MIN or year > YEAR_MAX:
        return None, warnings

    return year, warnings


def normalize_value_mxn(raw: str | None) -> tuple[float | None, list[str]]:
    if raw is None or not str(raw).strip():
        return None, []

    text = str(raw).strip()
    warnings: list[str] = []
    is_usd = "usd" in text.lower()

    cleaned = CURRENCY_PATTERN.sub("", text.replace(",", ""))
    if not cleaned:
        return None, warnings

    try:
        amount = float(cleaned)
    except ValueError:
        return None, warnings

    if text != cleaned and not is_usd:
        warnings.append("value_inferred")

    if is_usd:
        amount *= USD_TO_MXN_RATE
        warnings.append("usd_converted_to_mxn")

    return amount, warnings


def normalize_use(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None

    value = raw.strip().upper()
    aliases = {
        "PARTICULAR": "PARTICULAR",
        "CARGA": "CARGA",
        "PASAJEROS": "PASAJEROS",
        "PASSENGER": "PASAJEROS",
        "PASSENGERS": "PASAJEROS",
    }
    return aliases.get(value, value)
