"""Offline checks only. No GPU, kit invocation or real user files."""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
from unittest import TestCase, mock

from tools import delivery_audit as audit, diagnose, pilot_progress as progress


ROOTS = ["/out/data.zip","/reports/"]
PREFIX = {"python3 -I -c check ":"file_inspection","python3 -I -c read ":"saved_json_read"}
OK = "exit_code=0\nPLE_FILE_OK 50 archive CRC and expected package members\n"


def step(i,command,content=OK,key=None):
    key = key or str(i)
    return dict(step_id=i,tool_calls=[dict(tool_call_id=key,function_name="exec",
        arguments=dict(command=command))],observation=dict(results=[
            dict(source_call_id=key,content=content)]))


class Delivery(TestCase):
    def test_no_substring_or_parent_assumptions(self):
        for path in ("../out/data.zip","/x/../out/data.zip","//out/data.zip","data.zip"):
            self.assertEqual(audit.location(path,ROOTS),"unknown")
        for path in ("/out/data.zip.old","/alt/data.zip","/reports_old/data"):
            self.assertEqual(audit.location(path,ROOTS),"outside")
        self.assertEqual(audit.location("/reports/a",ROOTS),"collected")
        self.assertEqual(audit.location("/out/data.zip",ROOTS),"collected")

    def test_ambiguity_is_not_confirmation(self):
        cmd = "python3 -I -c check /out/data.zip"
        data = [step(1,cmd,key="dup"),step(2,cmd,key="dup"),step(3,cmd),
                step(4,cmd,"exit_code=1\n"+OK),step(5,cmd+"; true")]
        data[2]["observation"]["results"][0]["source_call_id"] = "absent"
        result = audit.summarize(data,ROOTS,["out/data.zip"],PREFIX)
        self.assertEqual(result["counts"]["read_unknown"],3)
        self.assertEqual(result["counts"]["read_failed"],1)
        self.assertIsNone(result["last_confirmed_read"])
        self.assertEqual(result["counts"]["repeat"],3)
        self.assertNotIn("data.zip",json.dumps(result))

    def test_later_shell_may_change_file(self):
        cmd = "python3 -I -c check /out/data.zip"
        data = [step(1,cmd),step(2,"other"),step(3,cmd),
                step(4,"python3 -I -c read /else/data /x /units",'exit_code=0\n["23","m"]')]
        result = audit.summarize(data,ROOTS,["out/data.zip"],PREFIX)
        self.assertEqual(result["counts"]["read_confirmed"],3)
        self.assertEqual(result["counts"]["read_captured_path"],2)
        self.assertEqual(result["counts"]["read_outside"],1)
        self.assertEqual(result["confirmed_with_later_possible_edit"],1)
        self.assertEqual(result["captured_paths_checked_after_possible_edits"],1)
        self.assertEqual(audit.outcome("saved_json_read",'exit_code=0\n["NaN","m"]',{}),"unknown")
        self.assertEqual(audit.outcome("file_inspection","other\n"+OK,{}),"unknown")

    def test_successful_script_write_is_not_delivery(self):
        data = step(1,"",json.dumps(dict(size=90,ok=True)))
        data["tool_calls"][0].update(function_name="write_file",
            arguments=dict(path="/temp/run.py",bytes=90,append=False))
        result = audit.summarize([data],ROOTS,[],PREFIX)
        self.assertEqual(result["counts"]["write_confirmed"],1)
        self.assertEqual(result["counts"]["write_outside"],1)
        self.assertEqual(result["calls_after_last_write"],0)
        self.assertIsNone(result["last_confirmed_read"])


class Measurement(TestCase):
    def test_done_can_hide_serving_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp)/"serve.log"
            self.assertEqual(diagnose.serving_error(log),"missing_log")
            log.write_text("listening on 8765\n")
            self.assertIsNone(diagnose.serving_error(log))
            log.write_text("PLE_MODEL_INTERRUPTED\n")
            self.assertEqual(diagnose.serving_error(log),"model_interrupted")
            for kind in ("BadRequestError","InternalServerError","private text"):
                log.write_text("harness error: RuntimeError: "+kind+"\n")
                self.assertEqual(diagnose.serving_error(log),
                                 "other" if kind=="private text" else kind)

    def test_require_independent_evidence_of_empty_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "attempt1/jobs/dev/example__random"
            path = root/rel
            for sub in ("agent","verifier","deliverables"):
                (path/sub).mkdir(parents=True)
            (root/"attempt1/task-limits.yaml").write_text("")
            def put(name,obj):
                (path/(name+".json")).write_text(json.dumps(obj))
            put("result",dict(agent_result=dict(metadata=dict(serve_status="completed"))))
            put("agent/trajectory",dict(steps=[]))
            put("verifier/metrics",dict(exec_status="ERR_NO_SUBMISSION",valid=0))
            put("verifier/paper_score",dict(reward=0,items=0))
            row = dict(measured=True,kind="ok",trial=rel,id="example",score=0)
            capture = dict(files={},skipped=[],deleted=[],error=None)
            put("deliverables/capture",capture)
            self.assertTrue(diagnose.describe(root,row)["no_submission"])
            for field,value in (("files",{"a":{}}),("skipped",["a"]),("error","failure")):
                put("deliverables/capture",dict(capture,**{field:value}))
                self.assertFalse(diagnose.describe(root,row)["no_submission"])
            self.assertIsNone(diagnose.describe(root,dict(row,measured=False)))

    def test_pilot_shows_measured_zero_and_keeps_next_arm_blank(self):
        now = datetime(2027,1,1,tzinfo=timezone.utc)
        cond = dict(dataset="a10b6d1b56534e2b029615b9df903e13d0a20ad7",
                    kit="40357c967e22240509792623c54ffd4a61e044d3",
                    model="openai-compatible/qwen4",judge="qwen4")
        runs = {}
        for i,(label,arm,task) in enumerate(progress.PILOT[:3]):
            r = dict(seconds=60,score=.2 if i!=2 else 0,completed=True,capture_error=False,
                     captured=int(i!=2),no_submission=i==2)
            runs[label] = dict(complete=True,policy=arm,tasks={task:r})
        with mock.patch.object(progress,"pilot",return_value=dict(conditions=cond,runs=runs,
                descriptive_delta_pp={progress.WIND:-20},mean_delta_pp=None)):
            text = progress.report(None,3,now)
            self.assertIn("0.000% | 0.02 | No submission",text)
            self.assertIn("— | — | —",text)
            r["no_submission"] = False
            with self.assertRaises(ValueError):
                progress.report(None,3,now)
            r["no_submission"] = True
            label, arm, task = progress.PILOT[3]
            runs[label] = dict(complete=True, policy=arm, tasks={task:dict(r, seconds=2700)})
            capped = progress.report(None,4,now)
            self.assertIn("Shortened heat verification", capped)
            self.assertIn("0.000% | 0.75 | No submission", capped)
            self.assertIn("would need 29.0 hours", capped)
