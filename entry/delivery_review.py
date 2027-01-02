"""Optional observation of model-requested ZIP checks in a single task.

No automatic reads, delivery decisions or claims. Only the model's existing
check_file action can supply an observation. An absolute mention is a hint.
"""
from pathlib import PurePosixPath
import re


REMINDER = (
    "\n[Delivery review] If a ZIP is required, prioritize a complete candidate "
    "and use check_file on the exact requested path after saving. Protect source "
    "files. Keep drafts separate. Verify engineering and contents independently."
)
ZIP_NAME = re.compile(r"(?<![A-Za-z0-9_.-])[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\.zip(?![A-Za-z0-9_-]|\.\w)",
                      re.I | re.ASCII)
ABSOLUTE = re.compile(r"(?<![\w./-])/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.zip(?![\w-]|\.\w)", re.I)


def mentioned_path(instruction, cwd):
    """Only an exact, unambiguous absolute mention can suppress a reminder."""
    if len(set(ZIP_NAME.findall(instruction))) != 1 or not cwd.is_absolute():
        return None
    paths = set()
    for m in ABSOLUTE.finditer(instruction):
        p = PurePosixPath(m[0])
        if str(p) == m[0] and ".." not in p.parts and p.is_relative_to(cwd):
            paths.add(str(p))
    return paths.pop() if len(paths) == 1 else None


class DeliveryReview:
    def __init__(self, session, policy, enabled):
        self.policy = policy
        self.enabled = enabled
        self.start = session.time_left()
        self.actions = 0
        self.sent = False
        self.active = bool(policy.verify and ZIP_NAME.search(session.instruction))
        self.path = (mentioned_path(session.instruction, PurePosixPath(session.workdir))
                     if self.active else None)

    def elapsed(self, left):
        if left is not None and self.start is not None:
            return max(0, int(self.start-left))
        return None

    def observe(self, name, args, left):
        self.actions += 1
        if not self.active or not self.path:
            return
        c = self.policy.counts
        status = self.policy.files.get(self.path)
        c["archive_current"] = int(status == "ok")
        c["archive_stale"] = int(status == "stale")
        if name != "check_file" or args.get("path") != self.path:
            return
        c["archive_checks"] += 1
        c["archive_check_failures"] += int(status != "ok")
        c.setdefault("archive_first_check_action", self.actions)
        if status == "ok":
            c.setdefault("archive_first_ok_action", self.actions)
            elapsed = self.elapsed(left)
            if elapsed is not None:
                c.setdefault("archive_first_ok_seconds", elapsed)

    def reminder(self, session, reserve):
        if not self.active or self.sent or not self.actions or session.cancelled.is_set():
            return ""
        left = session.time_left()
        if left is not None and left <= reserve + 45:
            return ""
        if self.actions < 16 and (left is None or self.start is None or left > .75*self.start):
            return ""
        if self.path and self.policy.files.get(self.path) == "ok":
            return ""
        self.sent = True
        self.policy.counts["archive_review_opportunity"] = self.actions
        if not self.enabled:
            return ""
        self.policy.counts["archive_reminders"] += 1
        return REMINDER
