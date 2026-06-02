from app.pipeline.context import HeaderDetectionResult, MappedRow
from app.strategies.column_synonyms import CANONICAL_FIELDS
from app.strategies.header_fallback_scoring import is_empty_row, is_page_separator_row


def _secondary_header_indices(header_detection: HeaderDetectionResult) -> set[int]:
    return {secondary.row_index for secondary in header_detection.secondary_headers}


def _mapping_for_row(row_index: int, header_detection: HeaderDetectionResult) -> dict[int, str]:
    mapping = dict(header_detection.column_mapping.mapping)
    for secondary in sorted(header_detection.secondary_headers, key=lambda item: item.row_index):
        if row_index > secondary.row_index:
            mapping = dict(secondary.column_mapping.mapping)
    return mapping


def should_skip_row(
    row_index: int,
    row: list[str | None],
    header_detection: HeaderDetectionResult,
) -> bool:
    if row_index < header_detection.row_index:
        return True
    if row_index == header_detection.row_index:
        return True
    if row_index in _secondary_header_indices(header_detection):
        return True
    if is_empty_row(row) or is_page_separator_row(row):
        return True
    return False


def map_row(
    row_index: int,
    row: list[str | None],
    column_mapping: dict[int, str],
) -> MappedRow:
    fields: dict[str, str | None] = {field_name: None for field_name in CANONICAL_FIELDS}

    for column_index, field_name in column_mapping.items():
        if column_index >= len(row):
            continue
        cell = row[column_index]
        if cell is None or not str(cell).strip():
            fields[field_name] = None
        else:
            fields[field_name] = str(cell).strip()

    return MappedRow(row_index=row_index, fields=fields)


def map_rows(
    raw_rows: list[list[str | None]],
    header_detection: HeaderDetectionResult,
) -> list[MappedRow]:
    mapped: list[MappedRow] = []

    for row_index, row in enumerate(raw_rows):
        if should_skip_row(row_index, row, header_detection):
            continue

        column_mapping = _mapping_for_row(row_index, header_detection)
        mapped.append(map_row(row_index, row, column_mapping))

    return mapped
