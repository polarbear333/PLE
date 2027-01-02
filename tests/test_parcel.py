"""Synthetic task receipts. No model calls, project files, or grader inputs."""
import hashlib
from io import BytesIO
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"entry"))
import parcel


def archive(entries):
    buf = BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,b in entries.items():
            z.writestr(name,b)
    return buf.getvalue()


def workbook(sheet="Values"):
    common = "http://schemas.openxmlformats.org"
    R = common+"/officeDocument/2006/relationships"
    S = common+"/spreadsheetml/2006/main"
    def rel(kind,path):
        return (f'<Relationships xmlns="{common}/package/2006/relationships">'
                f'<Relationship Id="r1" Type="{R}/{kind}" Target="{path}"/></Relationships>')
    return archive({
        "[Content_Types].xml":f'<Types xmlns="{common}/package/2006/content-types"/>',
        "_rels/.rels":rel("officeDocument","xl/workbook.xml"),
        "xl/workbook.xml":(f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets>'
                           f'<sheet name="{sheet}" sheetId="1" r:id="r1"/></sheets></workbook>'),
        "xl/_rels/workbook.xml.rels":rel("worksheet","worksheets/tab.xml"),
        "xl/worksheets/tab.xml":f'<worksheet xmlns="{S}"><sheetData><row r="1">'
                                '<c r="A1"><v>42</v></c></row></sheetData></worksheet>',
    })


class InstructionTests(unittest.TestCase):
    def get(self,text):
        return parcel.requirements(text,"/task")

    def test_explicit_list_with_input_and_repeated_locator(self):
        spec = self.get("""Read `info.md` first; write the deliverable to `/task/sub/out/package.zip`.
Write a complete `out/package.zip` early.
## Deliverables
Write **`out/package.zip`** containing exactly these two files:
**1. `measurements.xlsx`** — two worksheets.
* `First`: samples
* `Second`: summary
**2. `notes.md`** — include a rationale.
## Reference
1. `reference.pdf`
""")
        self.assertEqual(spec["path"],"/task/sub/out/package.zip")
        self.assertTrue(spec["exact"])
        self.assertEqual(spec["files"],["measurements.xlsx","notes.md"])
        self.assertEqual(spec["rules"]["measurements.xlsx"]["sheets"],["First","Second"])

    def test_explicit_enumeration_and_shared_file(self):
        spec = self.get("""Produce out/package.zip containing, for each floor Q in {B3, L2}:
1. `LEVEL_Q.dxf` — drawing
2. `LOADS_{Q}.xlsx` — two sheets

plus once:
3. `tags.csv` — columns `id, units`
### `LOADS_{Q}.xlsx`
| sheet | keys |
|---|---|
| `Load` | x |
| `Mass` | y |
""")
        self.assertEqual(spec["files"],["LEVEL_B3.dxf","LEVEL_L2.dxf","LOADS_B3.xlsx","LOADS_L2.xlsx","tags.csv"])
        self.assertEqual(spec["rules"]["LOADS_B3.xlsx"]["sheets"],["Load","Mass"])
        self.assertEqual(spec["rules"]["tags.csv"]["columns"],["id","units"])
        self.assertFalse(spec["exact"])

    def test_refuse_ambiguous_location(self):
        for msg in ("Read /task/source.zip","Do not write /task/a.zip",
                    "Save /task/a.zip or /task/b.zip", "Write ../a.zip", "Save /etc/a.zip",
                    "Create /task/../a.zip", "Write $x/a.zip", "Save /task/a.zip; write /task/b.zip"):
            with self.subTest(msg=msg):
                self.assertIsNone(self.get(msg)["path"])

    def test_refuse_ambiguous_requirements(self):
        for desc in ("", "either a.txt or b.txt", "one_{Q}.csv", "for each bay B: data_B.csv",
                     "exactly four files: one.md", "a.md and A.MD", "../in.txt",
                     "a.md. Save /task/p.zip containing b.md"):
            with self.subTest(desc=desc):
                self.assertFalse(self.get("Save /task/p.zip containing "+desc)["files"])

    def test_malformed_receipts_fail_closed(self):
        for result in (None,"exit code 0\nPLE_PARCEL {}",'exit code 1\nPLE_PARCEL {"status":"ok"}',
                       'exit code 0\nPLE_PARCEL {"status":"ok","issues":[],"version":"absent",'
                       '"unknowns":[],"evidence":["ok"],"members":{"a.txt":"bad"}}'):
            self.assertEqual(parcel.parse_result(result)["status"],"unknown")


@unittest.skipUnless(os.name=="posix","The evaluator uses a Linux task container")
class TaskReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dest = self.root/"package.zip"

    def run_read(self,manifest="containing one.md",path=None):
        spec = parcel.requirements(f"Save {self.dest} {manifest}",str(self.root))
        if path is not None:
            spec["path"] = str(path)
        cmd = parcel.inspect_command(spec)
        proc = subprocess.run(shlex.split(cmd),cwd=self.root,capture_output=True,text=True,timeout=15)
        self.assertEqual(proc.returncode,0,proc.stderr)
        result = parcel.parse_result("exit code 0\n"+proc.stdout)
        self.assertNotEqual(result["issues"],["No reliable package receipt"])
        return result

    def test_missing_and_malformed(self):
        self.assertEqual(self.run_read()["version"],"absent")
        self.assertEqual(self.run_read()["status"],"missing")
        self.dest.write_bytes(b"PK")
        got = self.run_read()
        self.assertEqual(got["status"],"malformed")
        self.assertEqual(got["version"],hashlib.sha256(b"PK").hexdigest())

    def test_valid_version_and_alt_path(self):
        original = archive({"one.md":"sample","helper.bin":b"x"})
        self.dest.write_bytes(original)
        stage = self.root/"bundle.stage"
        stage.write_bytes(archive({"one.md":"replacement"}))
        first = self.run_read()
        self.assertEqual(first["status"],"ok")
        self.assertEqual(first["version"],hashlib.sha256(original).hexdigest())
        self.assertEqual(first["members"]["one.md"],hashlib.sha256(b"sample").hexdigest())
        second = self.run_read(path=stage)
        self.assertEqual(second["status"],"ok")
        self.assertNotEqual(second["version"],first["version"])
        self.assertEqual(self.dest.read_bytes(),original)
        self.assertEqual(self.run_read(path=self.root.parent/"other.zip")["status"],"unknown")

    def test_wrong_archive_and_extra_member(self):
        self.dest.write_bytes(archive({"two.md":"data"}))
        result = self.run_read()
        self.assertEqual(result["status"],"incomplete")
        self.assertIn("Missing member one.md",result["issues"])
        self.dest.write_bytes(archive({"one.md":"data","two.md":"data"}))
        self.assertEqual(self.run_read("containing exactly one file: one.md")["status"],"incomplete")
        self.assertEqual(self.run_read("")["status"],"unknown")

    def test_csv_and_sheet_names(self):
        req = """containing:
1. `table.xlsx` — sheet `Values`
2. `samples.csv` — columns `id, unit`"""
        self.dest.write_bytes(archive({"table.xlsx":workbook(),"samples.csv":"id,unit\n1,A\n"}))
        self.assertEqual(self.run_read(req)["status"],"ok")
        self.dest.write_bytes(archive({"table.xlsx":workbook("Wrong"),"samples.csv":"id,name\n1,A\n"}))
        result = self.run_read(req)
        self.assertEqual(result["status"],"incomplete")
        self.assertEqual(len(result["issues"]),2)
        self.dest.write_bytes(archive({"table.xlsx":archive({"irrelevant.txt":"x"}),"samples.csv":"id,unit\n1,A\n"}))
        self.assertEqual(self.run_read(req)["status"],"malformed")

    def test_incomplete_even_with_unavailable_check(self):
        self.dest.write_bytes(archive({"drawing.zzz":b"x"}))
        self.assertEqual(self.run_read("containing drawing.zzz")["status"],"unknown")
        result = self.run_read("containing drawing.zzz and missing.csv")
        self.assertEqual(result["status"],"incomplete")
        self.assertIn("Missing member missing.csv",result["issues"])
        self.assertTrue(result["unknowns"])

    def test_does_not_follow_links(self):
        real = self.root/"real"
        real.mkdir()
        (real/"archive").write_bytes(archive({"one.md":"ok"}))
        self.dest.symlink_to(real/"archive")
        self.assertEqual(self.run_read()["status"],"unknown")
        alias = self.root/"alias"
        alias.symlink_to(real,target_is_directory=True)
        self.assertEqual(self.run_read(path=alias/"archive")["status"],"unknown")

    def test_rejects_unsafe_archive_members(self):
        link = zipfile.ZipInfo("link")
        link.external_attr = (stat.S_IFLNK|0o777)<<16
        for name in ("../escape","/absolute","a\\b","ONE.MD",link):
            with self.subTest(name=name):
                self.dest.write_bytes(archive({"one.md":"ok",name:"fake"}))
                self.assertEqual(self.run_read()["status"],"malformed")
                self.assertEqual(list(self.root.iterdir()),[self.dest])

    def test_detects_plain_corruption(self):
        for n in ("a.xlsx","a.pdf","a.json","a.md","a.csv"):
            with self.subTest(n=n):
                self.dest.write_bytes(archive({n:b"invalid" if n not in ("a.md","a.csv") else b""}))
                self.assertEqual(self.run_read("containing "+n)["status"],"malformed")


if __name__ == "__main__":
    unittest.main()
