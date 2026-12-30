"""Synthetic fixtures. Truth is specified here, independently of the tested policy."""
from controls import CASES

# Original controls retain their binary labels. "unknown" is an explicit block,
# distinct from both a numerical failure and a missing tool response.
EXPORTS = [(name, body, "pass" if valid else "fail" if name == "below" else "unknown")
           for name, body, valid in CASES] + [
    ("decimals", '{"yield":24.99999999999999999,"unit":"%"}', "fail"),
    ("duplicate", '{"yield":23,"yield":25,"unit":"%"}', "unknown"),
    ("string", '{"yield":"25","unit":"%"}', "unknown"),
    ("boolean", '{"yield":true,"unit":"%"}', "unknown"),
    ("unit absent", '{"yield":25}', "unknown"),
    ("unsupported", '{"yield":25,"unit":"pct"}', "unknown"),
]
TARGET = {"scope": "pump A", "revision": "R2"}

def rule(scope, revision, minimum):
    return dict(scope=scope, revision=revision, op=">=", limit=minimum, limit_unit="%")

A1 = rule("pump A", "R1", 25)
A2 = rule("pump A", "R2", 26)
A2_OTHER = rule("pump A", "R2", 25)
B3 = rule("pump B", "R3", 26)
# Each row is a separate evidence set. File is always 25%.
SOURCES = [
    ("current first", [A2, A1], "fail"),
    ("obsolete first", [A1, A2], "fail"),
    ("other equipment first", [B3, A2_OTHER], "pass"),
    ("other equipment last", [A2_OTHER, B3], "pass"),
    ("governing absent", [A1, B3], "unknown"),
    ("conflicting limits", [A2, A2_OTHER], "unknown"),
    ("scope missing", [dict(A2, scope="")], "unknown"),
    ("restored source", [A1, B3, A2], "fail"),
]

# A different schema, direction, dimension, unit scale and escaped field name.
RESERVED = [
    ("boundary", '{"a/b":[{"~n":1000,"u":"mm"}]}', "pass"),
    ("converted", '{"a/b":[{"~n":99,"u":"cm"}]}', "pass"),
    ("just over", '{"a/b":[{"~n":1.00000000000000001,"u":"m"}]}', "fail"),
    ("inches", '{"a/b":[{"~n":40,"u":"in"}]}', "fail"),
    ("dimension", '{"a/b":[{"~n":1,"u":"N"}]}', "unknown"),
    ("missing row", '{"a/b":[]}', "unknown"),
]
