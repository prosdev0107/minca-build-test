import re
import unicodedata
from dataclasses import dataclass

from app.strategies.column_synonyms import COLUMN_SYNONYMS

MIN_HEADER_SCORE = 3
FALLBACK_CONFIDENCE_BASE = 0.55
FALLBACK_CONFIDENCE_MAX = 0.70
FALLBACK_CONFIDENCE_PER_MATCH = 0.02

IDENTITY_FIELDS = frozenset({"vin", "plate", "brand"})

VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")
PLATE_PATTERN = re.compile(r"^[A-Z0-9]{2,4}-[A-Z0-9]{2,4}-[A-Z0-9]$", re.IGNORECASE)
NUMERIC_VALUE_PATTERN = re.compile(r"^\d{4,}$")
PAGE_SEPARATOR_PATTERN = re.compile(r"^---.*---$", re.IGNORECASE)


@dataclass(frozen=True)
class HeaderCandidate:
    row_index: int
    score: int
    mapping: dict[int, str]
    confidence: float


def normalize_cell(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    normalized = normalized.lower().strip()
    normalized = re.sub(r"[\$\"\[\]()]", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _build_synonym_lookup() -> list[tuple[str, str, str]]:
    """Return (normalized_synonym, canonical_field, original) sorted longest first."""
    entries: list[tuple[str, str, str]] = []
    for field_name, synonyms in COLUMN_SYNONYMS.items():
        for synonym in synonyms:
            entries.append((normalize_cell(synonym), field_name, synonym))
    entries.sort(key=lambda item: len(item[0]), reverse=True)
    return entries


_SYNONYM_LOOKUP = _build_synonym_lookup()


def _match_normalized_text(normalized: str) -> str | None:
    for synonym, field_name, _original in _SYNONYM_LOOKUP:
        if normalized == synonym:
            return field_name
        if " " in synonym and synonym in normalized:
            return field_name
    return None


def match_cell_to_field(cell: str) -> str | None:
    normalized = normalize_cell(cell)
    if not normalized:
        return None

    matched = _match_normalized_text(normalized)
    if matched is not None:
        return matched

    if "/" in cell:
        for part in cell.split("/"):
            part_normalized = normalize_cell(part)
            if not part_normalized:
                continue
            matched = _match_normalized_text(part_normalized)
            if matched is not None:
                return matched

    return None


def has_identity_column(mapping: dict[int, str]) -> bool:
    return bool(IDENTITY_FIELDS.intersection(mapping.values()))


def score_row(row: list[str | None]) -> tuple[int, dict[int, str]]:
    mapping: dict[int, str] = {}
    for index, cell in enumerate(row):
        if cell is None or not str(cell).strip():
            continue
        field_name = match_cell_to_field(str(cell))
        if field_name is not None and field_name not in mapping.values():
            mapping[index] = field_name

    return len(mapping), mapping


def is_empty_row(row: list[str | None]) -> bool:
    return not any(cell is not None and str(cell).strip() for cell in row)


def is_page_separator_row(row: list[str | None]) -> bool:
    for cell in row:
        if cell is None:
            continue
        text = str(cell).strip()
        if not text:
            continue
        if PAGE_SEPARATOR_PATTERN.match(text):
            return True
        lowered = text.lower()
        if "pagina" in lowered or "página" in lowered or "page 2" in lowered:
            return True
    return False


def _first_populated_cell(row: list[str | None]) -> str | None:
    for cell in row:
        if cell is not None and str(cell).strip():
            return str(cell).strip()
    return None


def _count_data_signals(row: list[str | None]) -> int:
    count = 0
    for cell in row:
        if cell is None:
            continue
        text = str(cell).strip()
        if not text:
            continue
        upper = text.upper()
        if YEAR_PATTERN.match(text):
            count += 1
        elif NUMERIC_VALUE_PATTERN.match(text.replace(",", "").replace(".", "")):
            count += 1
        elif PLATE_PATTERN.match(upper):
            count += 1
    return count


def is_data_row(row: list[str | None]) -> bool:
    first_cell = _first_populated_cell(row)
    if first_cell and VIN_PATTERN.match(first_cell.upper()):
        return True

    header_score, _ = score_row(row)
    data_signals = _count_data_signals(row)
    return data_signals >= 2 and header_score <= 1


def fallback_confidence(score: int) -> float:
    return min(
        FALLBACK_CONFIDENCE_MAX,
        FALLBACK_CONFIDENCE_BASE + FALLBACK_CONFIDENCE_PER_MATCH * score,
    )


def find_header_candidates(raw_rows: list[list[str | None]]) -> list[HeaderCandidate]:
    candidates: list[HeaderCandidate] = []

    for row_index, row in enumerate(raw_rows):
        if is_empty_row(row) or is_page_separator_row(row) or is_data_row(row):
            continue

        score, mapping = score_row(row)
        if score >= MIN_HEADER_SCORE and has_identity_column(mapping):
            candidates.append(
                HeaderCandidate(
                    row_index=row_index,
                    score=score,
                    mapping=mapping,
                    confidence=fallback_confidence(score),
                )
            )

    return candidates
