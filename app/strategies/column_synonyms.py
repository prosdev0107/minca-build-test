"""English/Spanish header aliases keyed by canonical field name."""

COLUMN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "vin": ("vin", "niv", "serial"),
    "plate": ("plate", "placa", "plates", "matricula"),
    "brand": ("brand", "marca", "make"),
    "model": ("model", "modelo"),
    "year": ("year", "ano", "año", "model year"),
    "value_mxn": (
        "insured value",
        "valor asegurado",
        "suma asegurada",
        "value",
        "sum insured",
        "insured value mxn",
        "valor asegurado mxn",
        "suma asegurada mxn",
    ),
    "use": ("use", "uso", "vehicle use", "tipo uso"),
}

CANONICAL_FIELDS = frozenset(COLUMN_SYNONYMS.keys())
