"""No real processes, grade lookups or model requests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import TestCase, mock

from tools import acquisition as q, acquisition_study as study, diagnose, info_audit
from tools import limit_watch as watch, recovery_audit, trajectories as sim
from tools import post_recheck
from tools.discover import Controller, generate


class Usage(TestCase):
    def sample(self,used):
        return dict(primary=dict(windowDurationMins=300,usedPercent=used,resetsAt=2000000000),
                    secondary=dict(windowDurationMins=10080,usedPercent=100))

    def test_ignore_weekly_and_other_buckets(self):
        data = dict(rateLimits=self.sample(100),
                    rateLimitsByLimitId={"other":self.sample(100),"codex":self.sample(17)})
        self.assertEqual(watch.meter(data)[0],17)
        del data["rateLimitsByLimitId"]["codex"]
        with self.assertRaises(ValueError):
            watch.meter(data)
        for bad in [None,False,float("nan"),-1]:
            with self.assertRaises(ValueError):
                watch.meter(dict(rateLimits=self.sample(bad)))

    def test_threshold_only_and_retry(self):
        with TemporaryDirectory() as tmp, mock.patch.object(watch,"Reader") as reader, \
                mock.patch.object(watch,"stop_hosts",side_effect=[False,True]) as stop, \
                mock.patch.object(watch.time,"sleep"):
            reset = time.time()+3600
            reader.return_value.poll.side_effect = [(100,time.time()-20),(99,reset),(100,reset)]
            watch.watch(None,Path(tmp),reset)
            self.assertEqual(reader.return_value.poll.call_count,3)
            self.assertEqual(stop.call_count,2)
            self.assertTrue((Path(tmp)/"shutdown-requested").exists())
            self.assertEqual(json.loads((Path(tmp)/"usage.json").read_text())["state"],"shutdown verified")

    def test_window_end_is_not_shutdown(self):
        with TemporaryDirectory() as tmp, mock.patch.object(watch,"stop_hosts") as stop:
            watch.watch(None,Path(tmp),0)
            stop.assert_not_called()


class Live(TestCase):
    def test_measure_literal_command_without_importing_snapshot(self):
        with TemporaryDirectory() as tmp:
            h = Path(tmp)/"harness.py"
            h.write_text('INSPECT = "unit-test"\nraise RuntimeError()\n')
            prefixes = diagnose.fingerprints(h)
            args = dict(command="python3 -I -c unit-test path")
            ev = diagnose.events([dict(tool_calls=[dict(arguments=args)])],prefixes)
            self.assertEqual(ev["file_inspection"]["n"],1)

    def test_no_transcript_and_no_false_zero(self):
        data = [dict(step_id=16,tool_calls=[dict(function_name="sensitive")],
                     observation=dict(results=[dict(content="sensitive exit_code: 1 Traceback (most recent call last)")]))]
        result = diagnose.events(data)
        self.assertNotIn("sensitive",json.dumps(result))
        self.assertEqual(result["nonzero_exit_marker"]["first"],16)
        self.assertIsNone(diagnose.describe(None,dict(measured=False,score=0)))

    def test_no_cross_task_traversal(self):
        with self.assertRaises(ValueError):
            diagnose.describe(Path("."),dict(id="one",measured=True,score=0,kind="ok",
                                             trial="../jobs/dev/two__x"))

    def test_scenario_inference_requires_disjoint_counts(self):
        s = dict(p=.5,failed=["one"],unregistered=["two"])
        data = dict(scenarios={"a":s,"b":s})
        self.assertEqual(diagnose.coverage(data)["inferred_credited"],4)
        s["unregistered"] = ["one"]
        self.assertIsNone(diagnose.coverage(data))
        s.update(unregistered=["two"],p=1.)
        self.assertIsNone(diagnose.coverage(data))


class Counterfactual(TestCase):
    def test_offline_readings_and_reference(self):
        for n in (802,858,912,944):
            a,full = info_audit.replay(n)
            self.assertEqual(a,generate(n))
            self.assertEqual(info_audit.resolve(a,full,"A1").versions[1:],a.versions[1:])
            self.assertEqual(info_audit.resolve(a,full,"A2").ref,a.ref)
            complete = info_audit.resolve(a,full,"A5")
            _,false,unsafe = info_audit.evaluate(complete,[q.P0])
            self.assertFalse(false or unsafe)
            for i,v in enumerate(complete.versions):
                for j,c in enumerate(v.checks):
                    self.assertEqual(c.state=="pass",a.truth[i][j])
                    self.assertIsNotNone(c.magnitude)

    def test_denominator_and_cluster_bootstrap(self):
        data = [dict(x=i%2,r=None) for i in range(10)]
        base = [dict(x=0,r=1) for _ in data]
        diff = info_audit.paired(data,base,[i//2 for i in range(10)],["x"],["r"])
        self.assertEqual(diff["x"]["ci95"],[.5,.5])
        self.assertIsNone(diff["r"]["delta"])
        self.assertIsNone(diff["r"]["ci95"])

    def test_fixed_evidence_does_not_invalidate_incumbent(self):
        c = Controller(b"rank=-1000*lost+p\nsolve=1-candidate\ncheck=stale\ncheckpoint=progress\n"
                       b"restore=regressed\nrepair=failed\nfinish=1\n")
        for seed in range(141,160,3):
            r = sim.simulate(seed,2,c,"provisional",24,late_change=False,audit=True)
            self.assertFalse(recovery_audit.summarize(r)["lost"])

    def test_costs_and_compact_messages(self):
        case = study.generate(0,610008)
        for arm in study.ARMS:
            r = study.trial(case,610008,6,arm)
            self.assertEqual(r["safe"]+r["unsafe"]+r["withheld"],1)
            if arm!="V6":
                self.assertLessEqual(r["spent"],3)
                self.assertLessEqual(r["spent"]+3*r["repairs"],6)
        for view in study.VIEWS[:4]:
            pending,_ = q.representation(case.world,case.versions,view)
            self.assertEqual(pending,q.representation(case.world,case.versions,"C0")[0])
        self.assertLessEqual(study.trial(case,610008,12,"V4","C4")["queries"],1)

    def test_reproduce_new_ordered_pair_incidents(self):
        # These are already-opened synthetic cases, not fresh transfer evidence.
        for seed,h in ((613018,6),(613018,12),(613091,12)):
            case = study.generate(3,seed)
            self.assertFalse(study.trial(case,seed,h,"V0")["unsafe"])
            with mock.patch.object(q,"decide",wraps=q.decide) as calls, \
                    mock.patch.object(study,"independent",wraps=study.independent) as labels:
                result = study.trial(case,seed,h,"V4")
                self.assertTrue(result["unsafe"])
                world,versions = calls.call_args_list[-2].args
                _,values,pick = labels.call_args_list[-2].args
                violations = [j for j,v in enumerate(values[pick]) if v>1 and
                              case.classes[j]==3 and case.actual[0][j]<=1]
                self.assertTrue(violations)
                for j in violations:
                    self.assertTrue(world.gates()[j].preserve)
                    self.assertEqual(versions[0].checks[j].state,"stale")
                    self.assertEqual(versions[pick].checks[j].state,"stale")

    def test_recheck_closed_cases_within_budget(self):
        rows,result = post_recheck.group((study.generate(3,seed),seed,h)
                                         for seed,h in post_recheck.FIXTURES)
        self.assertEqual(result["R0"]["unsafe"],3)
        self.assertEqual(result["R1"]["rechecked"],0)
        self.assertEqual(result["R2"]["unsafe"],0)
        self.assertEqual(result["R2"]["rechecked"],2)
        self.assertEqual(result["R2"]["safe_feasible"],3)
        for group in rows.values():
            for row in group:
                self.assertLessEqual(row["spent"]+3*row["repairs"],row["budget"])
