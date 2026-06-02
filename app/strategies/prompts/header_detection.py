"""Prompt templates for LLM-driven header detection."""

import json

from app.strategies.column_synonyms import COLUMN_SYNONYMS

MAX_ROWS_FOR_LLM = 30

HEADER_DETECTION_SYSTEM_PROMPT = """\
You are a spreadsheet header analyzer for Mexican insurance fleet files.

Brokers upload messy CSV/XLSX files. Your job is to inspect raw rows and return \
structured JSON describing where the column headers are and how they map to a fixed schema.

## Canonical fields

Every column you map must use exactly one of these field names:

| Field | Meaning | Common English headers | Common Spanish headers |
|-------|---------|------------------------|------------------------|
| vin | 17-char vehicle ID | VIN, Serial | NIV |
| plate | License plate | Plate, Plates | Placa, Matrícula |
| brand | Manufacturer | Brand, Make | Marca |
| model | Vehicle model | Model | Modelo |
| year | 4-digit model year | Year, Model Year | Año, Ano |
| value_mxn | Insured value in pesos | Insured Value, Insured Value (MXN), Value, Sum Insured | Valor Asegurado, Valor Asegurado MXN |
| use | Vehicle use type | Use, Vehicle Use | Uso, Tipo Uso |

## What counts as a header row

- A row whose cells are column labels (VIN, Marca, Placa, etc.), not vehicle data.
- VIN values are exactly 17 alphanumeric characters. A row of 17-char codes is DATA, not a header.
- License plates and years in data rows confirm a row is not a header.
- The first header row in the file is the primary header.
- Some files repeat headers after a page break or language switch (e.g. Spanish headers on page 1, \
English headers on page 2). List each additional header row in `secondary_headers`.

## Rows to ignore (do NOT treat as headers or data)

- Broker metadata above the table: company name, quote title, dates, "QUOTE REQUEST", blank rows.
- Page separators: e.g. "--- Página 2 / Page 2 ---".
- Subtotal or accessory lines mixed into the table (e.g. a row describing a trailer hitch with no VIN).

## Output rules

1. `header_row_index` — 0-based index of the primary header row.
2. `columns` — array of objects, each with `column_index` (0-based int) and `canonical_field` \
(one of the field names from the table above). Omit columns that do not match any canonical field.
3. `secondary_headers` — array of objects, each with `row_index` (0-based) and its own `columns` array. \
Use an empty array if there is only one header block.
4. `confidence` — float from 0.0 to 1.0 reflecting how certain you are about the header row and mappings. \
Use lower values when headers are ambiguous, bilingual-mixed in one row, or partially missing.

## Constraints

- Column indices must exist in the provided rows (0 to row width − 1).
- Map each canonical field at most once per header block.
- At least one identity column (vin, plate, or brand) must be mapped in the primary header.
- Return ONLY the JSON object. No markdown, no explanation.
"""


def build_header_detection_user_message(raw_rows: list[list[str | None]]) -> str:
    """Serialize a capped slice of raw rows for the LLM user message."""
    payload_rows: list[dict[str, object]] = []
    for index, row in enumerate(raw_rows[:MAX_ROWS_FOR_LLM]):
        cells = [cell if cell is not None else "" for cell in row]
        payload_rows.append({"index": index, "cells": cells})

    return json.dumps(
        {
            "total_rows_in_file": len(raw_rows),
            "rows": payload_rows,
            "canonical_fields": list(COLUMN_SYNONYMS.keys()),
        },
        ensure_ascii=False,
    )
