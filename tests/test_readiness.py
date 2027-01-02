from pathlib import PurePosixPath
from unittest import TestCase, IsolatedAsyncioTestCase

from tools.package_replay import proposals, cases, unrelated_zip
from tools.readiness_audit import compare_target, identify, leads, grade_leads


class TargetIdentification(TestCase):
    def test_explicit_output(self):
        for prefix in ("Deliver ", "Submit the final archive as ", "Output: ", "Save to "):
            self.assertEqual(identify(prefix+'"/task/final-2.zip".'),
                             ("identified","/task/final-2.zip"))
        self.assertEqual(identify("Submit /a.zip. Deliver /a.zip."), ("identified","/a.zip"))
        self.assertEqual(identify("Write the output to box.zip.")[1], "box.zip")
        self.assertEqual(identify("Submit result.zip."), ("identified","result.zip"))

    def test_misleading_or_unsafe(self):
        for text in ("See /a.zip", "Do not submit /a.zip", "Submit /a.zip as input",
                     "Submit /a.zip and /b.zip.", "Submit /output.zip.bak",
                     "Submit /foo/../bar.zip", "Submit /foo//bar.zip", "Submit /a*.zip",
                     "Submit -x.zip", "Submit /x.zip;rm", 'Write "a b.zip"',
                     "Save $DIR/x.zip", "Deliver https://example.org/out.zip",
                     "Save /a.zip. Extract /a.zip.", "Submit ./result.zip",
                     "Submit /a.zip. Write the output to /b.zip.",
                     "Submit /a.zip. Read source.zip.", "Export /path/{file}.zip",
                     "Do not deliver a.zip.", "This is an example output: /x.zip"):
            with self.subTest(text=text):
                self.assertIsNone(identify(text)[1])

    def test_absolute_and_relative_are_different(self):
        roots = ["/out/a.zip", "/more/"]
        self.assertEqual(compare_target("a.zip", roots, "/out/a.zip"), ("filename_only",None))
        self.assertEqual(compare_target("/out/a.zip", roots, "/out/a.zip"), ("exact",True))
        self.assertEqual(compare_target("/out/a.zip", roots, None), ("exact",None))
        self.assertEqual(compare_target("/more/a.zip", roots, "/out/a.zip"), ("inside_root",False))
        self.assertEqual(compare_target("/more2/a.zip", roots, "/out/a.zip"), ("wrong",None))


class ProposedNames(TestCase):
    def measure(self, *commands):
        steps = [dict(message="Given input.zip, submit result.zip and avoid extra.zip")]
        steps.extend(dict(tool_calls=[dict(function_name="exec", arguments={"command":c})])
                     for c in commands)
        return grade_leads(leads(steps), ["/out/result.zip"], None)

    def test_first_input_is_a_false_lead(self):
        r = self.measure("unzip input.zip", 'zipfile.ZipFile("result.zip",mode="w")', "true")
        self.assertFalse(r["shared"]["first_matches"])
        self.assertTrue(r["write"]["first_matches"])
        self.assertEqual(r["write"]["remaining"], 1)
        self.assertNotIn("input.zip",str(r))

    def test_zip_creation_can_still_be_wrong(self):
        r = self.measure("zip extra.zip file", "zip result.zip file")
        self.assertFalse(r["write"]["first_matches"])
        self.assertEqual(r["write"]["wrong"], 1)
        self.assertTrue(r["in_actions"])

    def test_ambiguous_action_does_not_make_a_proposal(self):
        r = self.measure("zip result.zip input.zip", "python build.py")
        self.assertIsNone(r["shared"]["first"])
        self.assertIsNone(r["write"]["first"])
        self.assertFalse(self.measure("python build.py")["in_actions"])


class EndpointContrast(IsolatedAsyncioTestCase):
    def test_relative_guess_can_be_wrong(self):
        cwd = PurePosixPath("/work")
        self.assertEqual(proposals("Output /work/sub/a.zip and a.zip.", cwd),
                         ("/work/a.zip", "/work/sub/a.zip"))
        self.assertEqual(proposals("Input /else/a.zip.",cwd), ("/work/a.zip",None))
        self.assertEqual(proposals("Output /work/../a.zip",cwd), ("/work/a.zip",None))
        self.assertEqual(proposals("/work/a.zip or /work/b.zip",cwd), (None,None))

    async def test_integrity_is_not_identity(self):
        rows = await cases(unrelated_zip())
        self.assertTrue(rows["intact"]["integrity_ok"])
        self.assertTrue(rows["other_valid"]["integrity_ok"])
        for scenario in ("missing","corrupt","directory","read_error","cancelled"):
            self.assertFalse(rows[scenario]["integrity_ok"])
        self.assertTrue(rows["cancelled"]["cancelled"])
        self.assertTrue(all(not row["ok_after_edit"] for row in rows.values()))
