import json
from unittest import TestCase

from tools.repeat_audit import summarize


def action(i, command="secret-command", content="exit_code=1\nbroken"):
    return dict(step_id=i, tool_calls=[dict(tool_call_id=str(i), function_name="exec",
        arguments={"command":command})], observation={"results":[
            dict(source_call_id=str(i), content=content)]})


class RepeatedShell(TestCase):
    def test_error_streak_and_recovery(self):
        same = [action(i, content="exit_code=-1\nµ") for i in range(1, 4)]
        result = summarize([*same, action(4, content="exit_code=0\nok"), action(5)])
        self.assertEqual(result["shell"], 5)
        self.assertEqual(result["same_request"], 4)
        self.assertEqual(result["same_result"], 2)
        self.assertEqual(result["longest_run"], 3)
        self.assertEqual(result["changed_result"], 2)
        self.assertEqual(result["failed_then_success"], 1)
        self.assertEqual(result["success_then_failed"], 1)
        self.assertEqual(result["adjacent_failed"], 2)
        self.assertEqual(result["adjacent_bytes"], 2 * len("exit_code=-1\nµ".encode()))

    def test_different_command_same_result_and_intervention(self):
        steps = [action(1), action(2,"another"), action(3), action(4), action(5)]
        steps[3]["tool_calls"][0]["function_name"] = "write_file"
        result = summarize(steps)
        self.assertEqual(result["comparable"], 4)
        self.assertEqual(result["repeated_results"], 3)
        self.assertEqual(result["same_result"], 2)
        self.assertEqual(result["adjacent"], 0)
        self.assertIsNone(result["first_digest_step"])
        self.assertFalse(result["digest_available"])

    def test_ambiguous_or_missing_result_invalidates_chain(self):
        for body in ([], [dict(source_call_id="2", content="text exit_code=0")],
                     [dict(source_call_id="2", content="exit_code=0")]*2):
            steps = [action(i) for i in range(1, 4)]
            steps[1]["observation"]["results"] = body
            result = summarize(steps)
            self.assertEqual(result["ambiguous"], 1)
            self.assertEqual(result["incomparable_repeat"], 2)
            self.assertEqual(result["same_result"], 0)
            self.assertEqual(result["longest_run"], 1)
        steps = [action(1),action(2)]
        steps[1]["tool_calls"][0]["tool_call_id"] = "1"
        self.assertEqual(summarize(steps)["ambiguous"], 2)

    def test_parallel_requests_are_not_sequential_retries(self):
        a, b = action(1), action(2)
        b["observation"]["results"].extend(a.pop("observation")["results"])
        result = summarize([a,b])
        self.assertEqual(result["incomparable_repeat"], 1)
        self.assertEqual(result["adjacent"], 0)
        with self.assertRaises(ValueError):
            summarize([b,a])

    def test_only_successful_exact_digest_no_contents_emitted(self):
        h = "ca"*32
        steps = [action(1, content="exit_code=1\n"+h),
                 action(2, content="exit_code=0\n"+h+"1"),
                 action(3, content="exit_code=0\n"+h.upper()+"  private.zip"),
                 action(4)]
        result = summarize(steps, h)
        self.assertEqual(result["first_digest_step"], 3)
        self.assertEqual(result["calls_after_digest"], 1)
        for private in (h,h.upper(),"secret-command","private.zip","broken"):
            self.assertNotIn(private, json.dumps(result))
        with self.assertRaises(ValueError):
            summarize(steps, ".*")
