"""Optional task-local, exact readback of long observations. No I/O or model calls."""

HEAD, TAIL, PAGE = 3000, 1000, 4000
THRESHOLD = 6000
CAPACITY = 4 * 1024 * 1024


class OutputPages:
    def __init__(self):
        self.saved = {}
        self.used = 0
        self.counts = dict(paged=0, recalls=0, omitted_chars=0, recall_chars=0, bypassed=0)

    @staticmethod
    def definition(tool):
        return tool(
            "read_output",
            "Read an exact slice of an earlier tool observation, not the current file. "
            "Use before relying on a skipped section. Offsets are zero-based characters. "
            "Optionally search forward for literal text. Reopen changed sources.",
            ["ref", "offset"], ref={"type": "string"},
            offset={"type": "integer", "minimum": 0},
            find={"type": "string", "maxLength": 256},
        )

    def preview(self, name, text):
        """Return None for the original clipping path. Never evict a published reference."""
        if name not in ("bash", "read_file") or len(text) <= THRESHOLD:
            return None
        if name == "bash" and not text.startswith("exit code 0\n"):
            return None
        if len(text) > CAPACITY - self.used:
            self.counts["bypassed"] += 1
            return None
        size = len(text.encode("utf-8"))
        if size > CAPACITY - self.used:
            self.counts["bypassed"] += 1
            return None
        ref = "out" + str(len(self.saved) + 1)
        self.saved[ref] = text
        self.used += size
        note = (f"\n[Partial {name} result {ref}, {len(text)} chars. "
                f"Skipped [{HEAD},{len(text)-TAIL}). Use read_output(ref=\"{ref}\", "
                f"offset={HEAD}) or search with find. Check omitted evidence before deciding.]\n")
        # compact() keeps the first 400 characters. Keep the receipt there.
        prefix = len("exit code 0\n") if name == "bash" else 0
        result = (text[:prefix] + f"[Saved observation {ref}, {len(text)} chars. Use read_output.]\n"
                  + text[prefix:HEAD] + note + text[-TAIL:])
        self.counts["paged"] += 1
        self.counts["omitted_chars"] += len(text) - len(result)
        return result

    def read(self, ref=None, offset=None, find="", **extra):
        self.counts["recalls"] += 1
        if (extra or not isinstance(ref, str) or ref not in self.saved or
                type(offset) is not int or offset < 0 or
                not isinstance(find, str) or len(find) > 256):
            return "Unknown result or invalid request. Check ref, offset and optional find."
        text = self.saved[ref]
        if offset >= len(text):
            return f"Offset outside {ref} ({len(text)} chars)."
        if find:
            match = text.find(find, offset)
            if match < 0:
                return f"No exact match in {ref} after offset {offset} inclusive."
            offset = max(offset, match - 400)
        end = min(offset + PAGE, len(text))
        result = f"[{ref} saved observation, [{offset},{end}) of {len(text)}]\n" + text[offset:end]
        self.counts["recall_chars"] += len(result)
        return result
