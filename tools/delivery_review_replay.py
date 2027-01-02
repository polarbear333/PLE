"""Controlled early-review experiment. Real verifier, scripted model and scratch writes."""
import argparse
import asyncio
from contextlib import nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
import shlex
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"entry"))
import serve
from delivery_review import REMINDER
from harness import INSPECT

CASES = ("missing","corrupt","intact","wrong_value","ignores","short","two_steps")
SIGNALS = ("blind","current","missing","false_positive","false_negative","charged")


def reusable(evidence, *, revision="B", loads_kn=(5,8)):
    """Synthetic witness only. It does not inspect or certify a ZIP."""
    return (type(evidence) is dict and set(evidence)=={"revision","unit","force"}
            and evidence["revision"] == revision and evidence["unit"] == "N"
            and type(evidence["force"]) is int
            and evidence["force"] == sum(loads_kn)*1000)


class Interruption(Exception):
    """No remaining completion slot in this synthetic sequence."""


class Scratch:
    def __init__(self, folder, case, signal="blind"):
        # Protocol paths are POSIX even when the disposable fixture lives on Windows.
        self.workdir = "/task" if os.name == "nt" else folder
        self.path = Path(folder)/"answer.zip"
        self.target = f"{self.workdir}/answer.zip"
        self.instruction = f"Save the total of 5 kN + 8 kN in N. Submit {self.target}."
        self.limits = {}
        self.mcp_servers = []
        self.cancelled = asyncio.Event()
        self.final_message = ""
        self.remaining = 3600
        self.calls = 0
        self.computed = case != "two_steps"
        self.in_progress = not self.computed
        self.before = case
        self.signal = signal
        self.evidence = None

    def notice(self):
        ready = reusable(self.evidence)
        # Deliberate noise controls. Never used for verification or publication.
        if self.signal == "false_positive":
            ready = True
        if self.signal == "false_negative":
            ready = False
        return "calculation available" if ready else "calculation unresolved"

    def time_left(self):
        return self.remaining

    def package(self, *, wrong=False):
        with ZipFile(self.path,"w") as z:
            z.writestr("force.json", json.dumps(dict(N=(5+8)*(1 if wrong else 1000))))

    async def exec(self, command, timeout_sec):
        self.calls += 1
        self.remaining -= 1
        if command == "observe":
            return dict(exit_code=0,output=self.notice())
        if command == "work":
            if self.calls == 16:
                if self.before == "corrupt":
                    self.path.write_bytes(b"PK")
                if self.before in ("intact","wrong_value"):
                    self.package(wrong=self.before=="wrong_value")
                if self.computed and self.signal != "missing":
                    self.evidence = dict(revision="B",unit="N",force=5000+8000)
                if self.signal not in ("blind","charged"):
                    return dict(exit_code=0,output=self.notice())
            if self.calls > 16 and self.in_progress:
                if self.computed:
                    self.package()
                else:
                    self.computed = True
            return dict(exit_code=0,output="progress")
        if command == "rebuild":
            if not self.computed:
                return dict(exit_code=1,output="no complete calculation")
            self.package()
            return dict(exit_code=0,output="created")
        if shlex.split(command) != ["python3","-I","-c",INSPECT,self.target]:
            raise AssertionError("unexpected synthetic action")
        proc = await asyncio.create_subprocess_exec(sys.executable,"-I","-c",INSPECT,str(self.path),
            cwd=self.path.parent, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            body, _ = await asyncio.wait_for(proc.communicate(),timeout=timeout_sec)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        return dict(exit_code=proc.returncode, output=body.decode("utf-8"))


def acceptable(path):
    """Independent endpoint check on the synthetic artifact only."""
    from zipfile import BadZipFile
    try:
        with ZipFile(BytesIO(path.read_bytes())) as z:
            return z.namelist()==["force.json"] and json.loads(z.read("force.json"))=={"N":13000}
    except (FileNotFoundError, BadZipFile, ValueError, KeyError):
        return False


async def replay(case, enabled, *, signal="blind", prefix_dir=None):
    if case not in CASES or signal not in SIGNALS:
        raise ValueError("unknown case")
    budget = 12 if case == "short" else 18
    if prefix_dir is not None and case not in ("missing","two_steps"):
        raise ValueError("only compare prefixes without writes")
    directory = TemporaryDirectory() if prefix_dir is None else nullcontext(prefix_dir)
    with directory as folder, patch.dict(os.environ, PLE_POLICY="verify",
            PLE_STRICT="0",PLE_REGISTER="0",PLE_CONTEXT_FIT="0",PLE_FEEDBACK="original",
            PLE_SOURCE_INDEX="off",PLE_DELIVERY_REVIEW=str(int(enabled))):
        session = Scratch(folder, case, signal)
        agent = serve.Agent(session)
        decisions = 0
        responds = case != "ignores"
        async def scripted(**kwargs):
            nonlocal decisions
            if decisions == budget or (prefix_dir is not None and decisions == 16):
                raise Interruption
            decisions += 1
            last = agent.messages[-1]["content"]
            name, args = "bash", {"command":"work"}
            # Reactive choices see only tool text, never session.computed,
            # the file, a scenario identity or a final evaluation.
            prompted = responds and REMINDER in last
            ready = last.startswith("exit code 0\ncalculation available\n")
            if prompted and signal == "charged":
                args = {"command":"observe"}
            elif ((prompted and (signal == "blind" or ready))
                    or (signal == "charged" and ready)):
                name, args = "check_file", {"path":session.target}
            elif last.startswith("exit code 1\nunverified"):
                args = {"command":"rebuild"}
            reply = serve.Reply()
            reply.calls[0] = dict(id=str(decisions), name=name, arguments=json.dumps(args),
                                  extra={}, function_extra={})
            reply.finish = "tool_calls"
            return reply
        agent.complete = scripted
        try:
            await agent.run()
        except Interruption:
            pass
        else:
            raise AssertionError("unexpected normal finish")
        if prefix_dir is not None:
            if session.calls != 16 or any(Path(folder).iterdir()):
                raise AssertionError("prefix mismatch")
            return agent.messages, agent.tools, agent.policy.metrics(), session.time_left()
        if decisions != budget or session.calls != budget or session.final_message:
            raise AssertionError("interruption or equal-budget contract violated")
        return dict(decisions=decisions, actions=session.calls, exists=session.path.is_file(),
                    acceptable=acceptable(session.path), metrics=agent.policy.metrics())


async def study():
    result = {}
    for case in CASES:
        a, b = [await replay(case, setting) for setting in (False,True)]
        result[case] = dict(off=a,on=b,change=int(b["acceptable"])-int(a["acceptable"]))
    return result


async def signal_study(original):
    if await study() != original:
        raise ValueError("frozen controls diverged")
    comparisons = {}
    for signal in SIGNALS:
        with TemporaryDirectory() as folder:
            a,b = [await replay(case, True, signal=signal, prefix_dir=folder)
                   for case in ("missing","two_steps")]
        rows = {case: await replay(case, True, signal=signal) for case in CASES}
        def changed(goal):
            return [case for case,r in rows.items() if r["acceptable"] == goal and
                    original[case]["off"]["acceptable"] != goal]
        comparisons[signal] = dict(same_prefix=a==b, cases=rows,
            gains=changed(True),losses=changed(False),
            acceptable=sum(r["acceptable"] for r in rows.values()),
            operations=sum(r["actions"] for r in rows.values()))
    return comparisons


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--signal-study",type=Path,help="frozen early review results")
    args = p.parse_args()
    report = (asyncio.run(signal_study(json.loads(args.signal_study.read_text(encoding="utf-8"))))
              if args.signal_study else asyncio.run(study()))
    with args.output.open("x") as f:
        json.dump(report,f,indent=2,allow_nan=False)
    for name, row in report.items():
        if args.signal_study:
            print(name,{k:v for k,v in row.items() if k!="cases"})
        else:
            print(name,row["change"],row["on"]["metrics"])
