"""Size-only replay of one successful shell observation per turn.

Pass a JSON array of character counts on stdin. No transcripts, model calls,
token estimates or prices. Assume one later request per observation, no
compaction and no extra reads. The final request has seen every observation.
"""
import json
import sys

from entry.output_pages import OutputPages


def replay(lengths):
    if not isinstance(lengths, list) or not lengths or len(lengths) > 10000 or any(
            type(n) is not int or not 0 <= n <= 30000 for n in lengths):
        raise ValueError("Expected 1–10000 Basic observation lengths, each at most 30000")
    pages = OutputPages()
    before = after = 0
    for i, n in enumerate(lengths):
        raw = "exit code 0\n".ljust(n, "x")[:n]
        visible = pages.preview("bash", raw) or raw
        repeats = len(lengths) - i
        before += repeats * n
        after += repeats * len(visible)
    return dict(observations=len(lengths), original_chars=sum(lengths),
                basic_replayed_chars=before, paged_replayed_chars=after,
                **pages.counts)


if __name__ == "__main__":
    print(json.dumps(replay(json.load(sys.stdin)), indent=2))
