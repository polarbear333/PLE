"""Local-only Basalt view of the same redacted dashboard as the subscription lab."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys

from load import root, work, i7

sys.path.insert(0, str(work.parents[1]))
from tools import plan_monitor


def read(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return default


def trial(row):
    clean = bool(row.get("clean") and row.get("comparable") and row.get("matched"))
    status = row.get("status", "")
    if row.get("score") is not None:
        status = "complete" if clean else "excluded"
    elif status == "Queued":
        status = "queued"
    elif status.startswith("Held"):
        status = "blocked"
    else:
        status = "interrupted" if row.get("failed") else "running"
    usage = row.get("tokens", {}) if row.get("matched") else {}
    progress = row.get("progress", {})
    keys = "tools checks cues decisions paged recalls omitted_chars recall_chars bypassed"
    return dict(id=row["label"], arm="Basic" if row["arm"]=="Base" else row["arm"],
                model="qwen4", task=row["task"], status=status, matched=clean, grade_ok=clean,
                score=row.get("score"), control_id=row.get("ref"), wall_s=row.get("wall_s"),
                requests=row.get("requests"), model_s=row.get("model_s") if clean else None,
                inputs=usage.get("input"), cached=usage.get("cache"), outputs=usage.get("output"),
                **{k:progress.get(k) for k in keys.split()})


def view():
    trials = read(root / "trials.json", {})
    state = read(root / "state.json", {})
    tests = []
    for n, label in [(1, "Evidence and format"), (2, "Extended speed")]:
        result = read(root / f"load{n}/screen.json")
        if result:
            tests.append(dict(name=label, status="review" if result["alerts"] else "passed",
                              detail=f"Median tok/s {result['median']} · Lowest free RAM "
                                     f"{result['min_free_ram']} GiB · Peak GPU {result['peak_temp']} °C "
                                     + ", ".join(result["alerts"])))
    events = [dict(at=x["window"], message=f"Median {x['median']} tok/s over {x['n']} samples")
              for x in trials.get("steady", [])]
    num = trials.get("active") or state.get("n", 1)
    data = read(root / f"load{num}/host.json", {})
    samples = data.get("samples", [])
    if samples:
        s = samples[-1]
        events.append(dict(at=f"{round(s[0])} s", message=f"GPU {s[3]} °C · Free VRAM {s[5]} GiB · "
                           f"Free RAM {s[6]} GiB · {s[7]} terminal requests"))
    return dict(model="qwen4", access="Local Basalt", billing="Local inference", updated=i7.utc(),
                phase=trials.get("phase") or state.get("phase", "Ready"),
                message="Trial tokens require matching server and relay counts. Setup calls are excluded.",
                runs=[trial(row) for row in trials.get("rows", [])], events=events, tests=tests)


def snapshot():
    plan_monitor.write(root / "monitor", view())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") != "127.0.0.1:8768" or self.path not in ("/", "/status.json"):
            return self.send_error(404)
        json_view = self.path == "/status.json"
        raw = plan_monitor.render(view())[0 if json_view else 1]
        self.send_response(200)
        self.send_header("Content-Type", ("application/json" if json_view else "text/html")+"; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8768), Handler).serve_forever()
