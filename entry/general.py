"""Small decision policy adapter for the ordinary agent. No evaluator access."""
from pathlib import PurePosixPath
import time

from decision import frozen
from observations import Observations
from delivery_review import ZIP_NAME, mentioned_path
from harness import Policy
from taskbridge import TaskError

CHECK = ("Review the saved deliverable before handoff. Confirm the required path and "
         "contents. If a consequential numerical decision remains unchecked, independently "
         "recompute it from the governing evidence and compare with the saved result. "
         "Keep a valid candidate intact. State any unresolved uncertainty.")
REPAIR = ("The requested archive could not be confirmed by the integrity check. "
          "Inspect the required output path and repair any actual defect. Preserve "
          "valid work and verify the saved result before finishing.")


class General(Observations):
    def __init__(self, session, policy, enabled, metrics):
        self.s, self.policy, self.enabled, self.metrics = session, policy, enabled, metrics
        self.ctrl = frozen()
        self.start = session.time_left()
        self.path = mentioned_path(session.instruction, PurePosixPath(session.workdir))
        self.active = bool(ZIP_NAME.search(session.instruction))
        self.used = set()
        self.dirty = True
        self.reset_counts()

    async def schedule(self, agent, final):
        s = self.s
        if not self.enabled or not self.active or final in self.used or s.cancelled.is_set():
            return ""
        left = s.time_left()
        if left is not None and left <= agent.finish_margin + 80:
            return ""
        if not final and (left is None or not self.start or left > .30*self.start):
            return ""
        c = self.stats
        self.used.add(final)
        c["decisions"] += 1
        state = dict(stale=int(self.dirty), failed=0)
        allowed = {"check", "repair", "finish"}
        cue = ""
        if self.ctrl.action(state, allowed) == "check":
            self.dirty = False
            guard = getattr(agent, "guard", None)
            if guard:
                failed = await guard.inspect()
                state.update(stale=0, failed=int(failed))
                left = s.time_left()
                if (not guard.used and left is not None and left >= agent.finish_margin+360
                        and self.ctrl.action(state, allowed) == "repair"):
                    await guard.repair()
                self.emit(True)
                return "" if final else guard.note()
            if self.path:
                # Use the same bounded read-only task tool as verify. Do not
                # expose its output, paths or archive contents in diagnostics.
                audit = Policy("verify")
                t = time.monotonic()
                try:
                    result = await audit.call("check_file", {"path": self.path}, agent.bash)
                except TaskError:
                    result = ""
                c["inspection_ms"] += round(1000*(time.monotonic()-t))
                ok = audit.files.get(self.path) == "ok"
                self.file_result(self.path, ok, result.startswith("exit code 1\nunverified "))
                state.update(stale=0, failed=int(not ok))
                if self.ctrl.action(state, allowed) == "repair":
                    cue = REPAIR
            if not cue and c["cues"] == 0:
                cue = CHECK
        left = s.time_left()
        if s.cancelled.is_set() or (left is not None and left <= agent.finish_margin+45):
            cue = ""
        c["cues"] += int(bool(cue))
        self.emit(True)
        return ("\n[Review] "+cue) if cue else ""
