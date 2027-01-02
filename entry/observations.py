"""Passive per-task counters. No task content or identifiers leave this object."""
import json
import sys


class Observations:
    def reset_counts(self):
        self.detected = {}
        self.edits = 0
        self.stats = dict(tools=0, checks=0, misses=0, cues=0, rechecks=0, failures=0,
                          repair_steps=None, first_ok=None, first_s=None, passed=0,
                          failed_checks=0, stale=0, decisions=0, inspection_ms=0,
                          eligible=int(self.active), exact=int(bool(self.path)))
        self.last = None

    def emit(self, force=False):
        if not self.metrics:
            return
        c = self.stats
        values = list(self.policy.saved_checks.values())
        c.update(passed=values.count("ok"), failed_checks=values.count("failed"),
                 stale=values.count("stale"))
        if self.policy.register:
            results = list(self.policy.register.results.values())
            c.update(matched_rows=results.count("matched"), clauses=len(results))
        sign = tuple(v for k,v in c.items() if k!="tools")
        if force or self.last != sign or c["tools"] % 8 == 0:
            self.last = sign
            print("PLE7_EVENT", json.dumps(c, separators=(",",":")), file=sys.stderr, flush=True)

    def file_result(self, path, ok, definite):
        c = self.stats
        c["checks"] += 1
        if not ok:
            c["misses"] += 1
            if definite:
                c["failures"] += 1
                self.detected.setdefault(path, (c["tools"], self.edits))
            return
        if path == self.path and c["first_ok"] is None:
            c["first_ok"] = c["tools"]
            left = self.s.time_left()
            if None not in (left,self.start):
                c["first_s"] = max(0, round(self.start-left))
        if path in self.detected:
            step, version = self.detected.pop(path)
            if version < self.edits:
                c["rechecks"] += 1
                c["repair_steps"] = c["tools"] - step

    def observe(self, name, args, result, mcp):
        self.stats["tools"] += 1
        if name in ("bash","write_file","edit_file","mcp_call") or name in mcp:
            self.dirty = True
            self.edits += 1
        if name == "check_file" and self.policy.verify and isinstance(args.get("path"),str):
            key = args["path"]
            self.file_result(key, self.policy.files.get(key) == "ok" and result.startswith("exit code 0\nPLE_FILE_OK "),
                             result.startswith("exit code 1\nunverified "))
        self.emit()


    def claim(self, text):
        # Conservative whole-answer signal for research only. All other claims
        # are unknown and are excluded from the silent-failure denominator.
        import re
        words = r"(?:all (?:hard )?(?:constraints|requirements|checks) (?:are |have been )?(?:satisfied|met|passed)|all checks pass)"
        if isinstance(text, str) and re.fullmatch(words+r"[.!]?", text.strip(), re.I):
            self.stats["claim"] = 1
