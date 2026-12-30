"""The local server must be an explicit development choice on both commands."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import run


class LocalProfile(unittest.TestCase):
    endpoint = "http://172.20.10.1:18080/v1"

    def preview(self, *args):
        return subprocess.run([sys.executable, run.__file__, "qa-local-preview",
                               "--policy", "verify", *args], text=True, capture_output=True)

    def test_private_url_both_commands_and_no_export(self):
        args = ["--model", "qwen4", "--model-base-url", self.endpoint]
        result = self.preview(*args, "--metrics", "--register")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("--model-base-url " + self.endpoint), 2)
        self.assertIn("--no-export", result.stdout)
        self.assertIn("--attempts 1", result.stdout)
        self.assertIn("--trials 1", result.stdout)
        self.assertIn("Dry run", result.stdout)
        for bad in (["--final","--tasks","all"], ["--export"], ["--export","--metrics","--tasks","all"]):
            self.assertEqual(self.preview(*args, *bad).returncode, 2)
        export = self.preview(*args, "--export", "--tasks", "all")
        self.assertEqual(export.returncode, 0)
        self.assertNotIn("--no-export",export.stdout)

    def test_no_accidental_default_or_other_host(self):
        self.assertEqual(self.preview("--model","qwen4").returncode, 2)
        for endpoint in ("https://llm.example.org/v1", "http://0.0.0.0:8080/v1",
                         "http://1.1.1.1:8080/v1", "http://user:123@127.0.0.1:8000/v1",
                         self.endpoint+"?key=oops", "http://localhost:9000/"):
            result = self.preview("--model","qwen4","--model-base-url",endpoint)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(endpoint, result.stdout+result.stderr)
        for model in ("opus", "argon", "astra"):
            self.assertEqual(self.preview("--model",model,"--model-base-url",self.endpoint).returncode,2)

    def test_ablation_and_release_boundaries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before = run.snapshot("qwen4","verify",root/"before",metrics=True)
            after = run.snapshot("qwen4","verify",root/"after",register=True,metrics=True)
            self.assertEqual([f for f in before if before[f]!=after[f]], ["submission.yaml"])
            local = (root/"after"/"submission.yaml").read_text()
            self.assertIn('PLE_REGISTER: "1"', local)
            self.assertIn('PLE_METRICS: "1"', local)
            self.assertIn('model_api: openai-compatible/qwen4', local)
            self.assertNotIn("api-key", local)
            self.assertIn("workbook.py",after)
            self.assertNotIn("basalt_bridge.py",after)
            run.snapshot("opus","verify",root/"target")
            target = (root/"target"/"submission.yaml").read_text()
            self.assertNotIn("model_base_url",target)
            self.assertNotIn("PLE_METRICS",target)
            self.assertNotIn("PLE_REGISTER",target)
