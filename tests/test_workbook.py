"""Synthetic spreadsheet packages only. No external spreadsheet library or PLE data."""
import asyncio
from io import BytesIO
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "entry"))
from workbook import read_rows

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/relationships"


def archive(files):
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buf.getvalue()


def package(rows, *, target="worksheets/sheet3.xml", extra=None):
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet.main+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{P}"><Relationship Id="r1" Type="{R}/officeDocument"'
            ' Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets>'
            '<sheet sheetId="9" name="Register" r:id="r2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{P}">'
            f'<Relationship Id="r2" Type="{R}/worksheet" Target="{target}"/>'
            f'<Relationship Id="r5" Type="{R}/sharedStrings" Target="sharedStrings.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData/></worksheet>',
        "xl/worksheets/sheet3.xml": f'<worksheet xmlns="{S}"><sheetData>{rows}</sheetData></worksheet>',
        "xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><r><t>Plan</t></r><r><t> Ω</t></r>'
            '<rPh sb="0" eb="1"><t>omit phonetics</t></rPh></si></sst>',
    }
    return archive({**files, **(extra or {})})


async def task(command, timeout_sec):
    # Substitute the active interpreter, including on hosts without a python3 alias.
    argv = shlex.split(command)
    assert argv[:3] == ["python3", "-I", "-c"]
    p = await asyncio.to_thread(subprocess.run, [sys.executable, *argv[1:]],
                                text=True, capture_output=True, timeout=timeout_sec)
    return f"exit code {p.returncode}\n{p.stdout}{p.stderr}"


ROWS = ('<row r="2"><c r="A2" t="s"><v>0</v></c><c r="C2" t="inlineStr">'
        '<is><t>§3 &amp; notes</t></is></c><c r="D2" t="n"/></row>'
        '<row r="9"><c r="AA9"><v>4.999999999999999999</v></c></row>')


class WorkbookTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "owner's $(echo) sheet.xlsx"

    async def read(self, data, **kwargs):
        self.path.write_bytes(data)
        return await read_rows(str(self.path), "Register", task, **kwargs)

    async def test_coordinates_literals_and_exact_member(self):
        expected = {2: {"A": "Plan Ω", "C": "§3 & notes"}, 9: {"AA": "4.999999999999999999"}}
        self.assertEqual(await self.read(package(ROWS)), expected)
        self.path = self.path.with_suffix(".zip")
        member = "final/book.XLSX"
        data = archive({"scratch/book.XLSX": package(""),
                        member: package(ROWS, target="/xl/worksheets/sheet3.xml")})
        self.assertEqual(await self.read(data, member=member), expected)
        self.assertEqual(await self.read(data, member="scratch/book.XLSX"), {})
        for name in ("book.XLSX", "", "final/book.xlsx"):
            with self.assertRaises(ValueError):
                await self.read(data, member=name)

    async def test_formula_is_never_read_as_a_literal(self):
        data = package(ROWS + '<row r="12"><c r="F12"><f>9*9</f><v>7</v></c></row>')
        with self.assertRaisesRegex(ValueError, "formula"):
            await self.read(data)
        self.assertEqual(await self.read(data, columns=["C"]), {2: {"C": "§3 & notes"}})
        spill = ('<row r="3"><c r="B3"><f t="array" ref="B3:C3">A1:B1</f></c>'
                 '<c r="C3"><v>42</v></c></row>')
        with self.assertRaisesRegex(ValueError, "formula"):
            await self.read(package(spill), columns=["C"])

    async def test_reads_are_fresh_and_never_return_partial_rows(self):
        self.assertIn(9, await self.read(package(ROWS)))
        self.assertEqual(await self.read(package("")), {})
        self.assertIn(2, await self.read(package(ROWS)))
        with self.assertRaisesRegex(ValueError, "exact name"):
            await read_rows(str(self.path), "register", task)
        big = "".join(f'<row r="{i}"><c r="A{i}" t="str"><v>{"x"*2000}</v></c></row>'
                      for i in range(1, 20))
        with self.assertRaisesRegex(ValueError, "too large"):
            await self.read(package(big))
        self.assertEqual(await self.read(package(big), columns=["B"]), {})

    async def test_duplicate_invalid_and_unsupported_cells(self):
        for bad in ('<c r="A3"/>', '<c r="A2"/><c r="A2"/>', '<c r="XFE2"/>',
                    '<c r="C2" t="s"><v>-1</v></c>', '<c r="C2" t="e"><v>#REF!</v></c>',
                    '<c r="C2"><v>NaN</v></c>', '<c r="C2"><v>1</v><v>2</v></c>'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                await self.read(package(f'<row r="2">{bad}</row>'))
        with self.assertRaises(ValueError):
            await self.read(package(ROWS + ROWS))

    async def test_unsafe_missing_or_oversized_parts(self):
        for extra in ({"../bad": ""}, {"xl/Workbook.xml": ""}, {"xl/vbaProject.bin": ""},
                      {"xl/externalLinks/externalLink1.xml": ""},
                      {"_rels/.rels": f'<Relationships xmlns="{P}"><Relationship Type="{R}/officeDocument"'
                          ' Target="xl/decoy.xml"/></Relationships>'},
                      {"xl/workbook.xml": '<!DOCTYPE x><x/>'},
                      {"xl/worksheets/sheet3.xml": " " * (4 * 1024**2 + 1)}):
            with self.subTest(part=next(iter(extra))), self.assertRaises(ValueError):
                await self.read(package(ROWS, extra=extra))
        for data in (b"bad", package(ROWS, target="../missing.xml"), package(ROWS * 500)[:32]):
            with self.assertRaises(ValueError):
                await self.read(data)
        self.path = self.path.with_suffix(".zip")
        with self.assertRaises(ValueError):
            await self.read(archive({"../book.xlsx": package(ROWS)}), member="../book.xlsx")

    async def test_incomplete_response_or_bad_locator(self):
        for response in (None, "exit code 0 (timed out)\n2 []", "exit code 0\n4 []",
                         "exit code 0\n2 {}", "exit code 0\n2 [x"):
            with self.assertRaises(ValueError):
                await read_rows("/task/out.xlsx", "Register", AsyncMock(return_value=response))
        mock = AsyncMock()
        for columns in ([], ["A", "A"], ["A9"], ["XFE"], "ABC"):
            with self.assertRaises(ValueError):
                await read_rows("/task/out.xlsx", "Register", mock, columns=columns)
        mock.assert_not_awaited()
