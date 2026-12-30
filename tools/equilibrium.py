"""Offline falsification probe for a single, idealized load case.

One pin and one roller at the ends of a horizontal span. The only load is
a positive, uniform downward line load over the whole span. Chords form a
pure couple at a constant perpendicular separation. The drawing specifies
equal intervals including both endpoints. All outputs are magnitudes.

Read an independently selected governing sheet and the delivered sheet
through the evaluator. Each row is a unique field (A), literal (B) and unit
(C for quantities). The caller must resolve which source governs. This
checks exact arithmetic on synthetic records, not engineering adequacy.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
import re

from entry.workbook import read_rows


@dataclass(frozen=True)
class Sheet:
    path: str
    sheet: str
    member: str = ""


SYSTEM = "simple span, uniform line load, equal intervals, constant chord arm"
UNITS = {"m": {"m": 1, "mm": Fraction(1, 1000)},
         "N": {"N": 1, "kN": 1000},
         "N/m": {"N/m": 1, "kN/m": 1000}}
DIMENSIONS = {"spacing": "m", "left": "N", "right": "N", "shear": "N", "chord": "N"}


async def _read(book, bash):
    rows = await read_rows(book.path, book.sheet, bash, book.member)
    fields = {}
    for row in rows.values():
        name = row.get("A", "")
        if not name.strip() or name in fields or not row.get("B", "").strip() or row.keys() - {"A", "B", "C"}:
            raise ValueError("Ambiguous or incomplete row")
        fields[name] = (row["B"], row.get("C"))
    return fields


def _quantity(fields, name, dimension):
    raw, unit = fields.pop(name, ("", None))
    if unit not in UNITS[dimension] or len(raw) > 64 or not re.fullmatch(
            r"[+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?", raw):
        raise ValueError(f"Missing or invalid quantity: {name}")
    value = Fraction(Decimal(raw)) * UNITS[dimension][unit]
    if value <= 0:
        raise ValueError(f"Expected positive {name}")
    return value


def _text(fields, key):
    value, unit = fields.pop(key, ("", None))
    if not value.strip() or unit is not None:
        raise ValueError(f"Missing or invalid {key}")
    return value


async def audit(source, delivered, bash, *, document, clause, scope, as_of):
    """Return exact SI values, wrong outputs and limit breaches. Gaps raise ValueError."""
    if source.path == delivered.path or type(as_of) is not date:
        raise ValueError("Require separate inputs and a date")
    basis = await _read(source, bash)
    design = await _read(delivered, bash)
    for field, expected in (("document", document), ("clause", clause),
                            ("scope", scope), ("system", SYSTEM)):
        if any(_text(rows, field) != expected for rows in (basis, design)):
            raise ValueError(f"Unsupported or mismatched {field}")
    if _text(basis, "revision") != _text(design, "revision"):
        raise ValueError("Inconsistent revision")
    start, end = (date.fromisoformat(_text(basis, k)) for k in ("effective", "through"))
    if not start <= as_of <= end or _text(design, "as_of") != as_of.isoformat():
        raise ValueError("Date outside scope")

    def agreed(key, dimension):
        actual = _quantity(design, key, dimension)
        if actual != _quantity(basis, key, dimension):
            raise ValueError(f"Source mismatch: {key}")
        return actual

    span, arm = agreed("span", "m"), agreed("arm", "m")
    load = agreed("load", "N/m")
    count = _text(design, "intervals")
    if not re.fullmatch("[1-9][0-9]{0,8}", count):
        raise ValueError("Expected positive interval count")
    # Uniform resultant at midspan. Moment balance fixes the right reaction,
    # force balance the left. Shear is linear, zero at midspan (peak moment).
    total, mid = load * span, span / 2
    right = total * mid / span
    left = total - right
    moment = left * mid - load * mid**2 / 2
    exact = dict(spacing=span / int(count), left=left, right=right,
                 shear=max(left, right), chord=moment / arm)
    wrong, over = [], []
    for key, dim in DIMENSIONS.items():
        if _quantity(design, key, dim) != exact[key]:
            wrong.append(key)
        if exact[key] > _quantity(basis, f"max_{key}", dim):
            over.append(key)
    if basis or design:
        raise ValueError("Unsupported extra fields")
    return {"computed": exact, "incorrect": wrong, "over_limit": over}
