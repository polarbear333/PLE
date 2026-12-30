"""Synthetic exact arithmetic controls for the separate offline probe."""
from datetime import date
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.equilibrium import audit, Sheet
from test_workbook import archive, package, task


CONTEXT = dict(document="Brief", clause="4", scope="bay A")
COMMON = dict(**CONTEXT, revision="R2",
              system="simple span, uniform line load, equal intervals, constant chord arm")
SOURCE = dict(**COMMON, effective="2024-01-01", through="2024-06-30",
              span=("12", "m"), arm=("2", "m"), load=("4", "kN/m"),
              max_spacing=("2", "m"), max_left=("24", "kN"), max_right=("24", "kN"),
              max_shear=("24", "kN"), max_chord=("36", "kN"))
DELIVERY = dict(**COMMON, as_of="2024-06-30", span=("12000", "mm"), arm=("2", "m"),
                load=("4000", "N/m"), intervals="6", spacing=("2000", "mm"),
                left=("24000", "N"), right=("24", "kN"), shear=("24000", "N"),
                chord=("36", "kN"))


def sheet(fields):
    rows = []
    for i, (name, value) in enumerate(fields.items(), 1):
        row = f'<row r="{i}"><c r="A{i}" t="str"><v>{name}</v></c>'
        if isinstance(value, str):
            row += f'<c r="B{i}" t="str"><v>{escape(value)}</v></c>'
        else:
            num, unit = value
            row += f'<c r="B{i}"><v>{num}</v></c><c r="C{i}" t="str"><v>{unit}</v></c>'
        rows.append(row + "</row>")
    return package("".join(rows))


class EquilibriumTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "brief.xlsx"
        self.output = Path(tmp.name) / "delivery.zip"

    async def check(self, *, source=SOURCE, design=DELIVERY):
        self.source.write_bytes(sheet(source))
        self.output.write_bytes(archive({"scratch.xlsx": sheet(DELIVERY),
                                         "final.xlsx": sheet(design)}))
        return await audit(Sheet(str(self.source), "Register"),
                           Sheet(str(self.output), "Register", "final.xlsx"), task,
                           **CONTEXT, as_of=date(2024, 6, 30))

    async def test_valid_limits_equal_and_units_invariant(self):
        result = await self.check()
        self.assertEqual(result, {"computed": {"left": 24000, "right": 24000, "shear": 24000,
                                                "chord": 36000, "spacing": 2},
                                  "incorrect": [], "over_limit": []})
        self.assertEqual(await self.check(design=dict(DELIVERY, arm=("2000", "mm"),
                                                      chord=("36000.0", "N"))), result)

    async def test_detect_each_wrong_value_despite_correct_scratch_copy(self):
        for field in ("spacing", "left", "right", "shear", "chord"):
            with self.subTest(field=field):
                result = await self.check(design={**DELIVERY, field: ("1", DELIVERY[field][1])})
                self.assertEqual(result["incorrect"], [field])
                self.assertEqual(result["over_limit"], [])

    async def test_exact_breach_independent_of_reported_value(self):
        result = await self.check(source=dict(SOURCE, max_chord=("35.99999999999999999", "kN")),
                                  design=dict(DELIVERY, chord=("35", "kN"), intervals="5"))
        self.assertEqual(result["over_limit"], ["spacing", "chord"])
        self.assertEqual(result["incorrect"], ["spacing", "chord"])

    async def test_accurate_report_can_still_exceed_limits(self):
        result = await self.check(source=dict(SOURCE, max_left=("23000", "N"),
                                              max_shear=("23", "kN")))
        self.assertEqual(result["incorrect"], [])
        self.assertEqual(result["over_limit"], ["left", "shear"])

    async def test_changed_load_recomputed_instead_of_reusing_old_results(self):
        source = dict(SOURCE, load=("5", "kN/m"))
        design = dict(DELIVERY, load=("5000", "N/m"))
        result = await self.check(source=source, design=design)
        self.assertEqual(result["computed"]["chord"], 45000)
        self.assertEqual(result["incorrect"], ["left", "right", "shear", "chord"])
        self.assertEqual(result["over_limit"], result["incorrect"])
        self.assertFalse((await self.check())["over_limit"])

    async def test_inapplicable_or_incomplete_data_never_pass(self):
        for key, value in (("arm", ("2.1", "m")), ("span", ("12", "mm")),
                           ("load", ("4", "N")), ("scope", "bay B"), ("revision", "R1"),
                           ("as_of", "2024-01-01"), ("system", "cantilever"),
                           ("intervals", "0"), ("point_load", ("1", "N"))):
            with self.subTest(delivery=key), self.assertRaises(ValueError):
                await self.check(design={**DELIVERY, key: value})
        for key, value in (("effective", "2024-07-01"), ("through", "2024-06-29"),
                           ("document", "Other"), ("clause", ""), ("max_shear", ("50", "m"))):
            with self.subTest(source=key), self.assertRaises(ValueError):
                await self.check(source={**SOURCE, key: value})
        with self.assertRaises(ValueError):
            await self.check(source={k: v for k, v in SOURCE.items() if k != "revision"})
