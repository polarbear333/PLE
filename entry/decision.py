"""A bounded expression interpreter. Policy text never executes as Python."""
import ast
import math
import operator
from pathlib import Path

RANK = {"p", "hard", "lost", "mag", "risk", "peak", "unknown", "linked", "major"}
STATE = {"left", "failed", "stale", "regressed", "feasible", "saved", "attempts",
         "candidate", "conflicts", "missing", "branch", "progress", "cost"}
ACTIONS = {"search", "bind", "solve", "check", "repair", "checkpoint", "restore",
           "branch", "abandon", "optimize", "finish"}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Lt: operator.lt, ast.Gt: operator.gt, ast.Eq: operator.eq}


def expression(node, names):
    if isinstance(node, ast.Name) and node.id in names:
        return operator.itemgetter(node.id)
    if isinstance(node, ast.Constant) and type(node.value) in (float, int) and abs(node.value) <= 1e6:
        return lambda s: node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = expression(node.operand, names)
        return lambda s: -value(s)
    if isinstance(node, ast.IfExp):
        cond, yes, no = [expression(n, names) for n in (node.test, node.body, node.orelse)]
        return lambda s: yes(s) if cond(s) else no(s)
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        op = OPS[type(node.op)]
        a, b = expression(node.left, names), expression(node.right, names)
        return lambda s: op(a(s), b(s))
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in OPS:
        op = OPS[type(node.ops[0])]
        a, b = expression(node.left, names), expression(node.comparators[0], names)
        return lambda s: op(a(s), b(s))
    raise ValueError("outside policy language")


class Controller:
    def __init__(self, raw, cap=4096):
        if len(raw) > cap or b"\r" in raw or len(raw) > 65536:
            raise ValueError("policy size or line endings")
        self.raw = raw
        tree = ast.parse(raw.decode("utf8"))
        self.rules = []
        self.rank = None
        for line in tree.body:
            if not isinstance(line, ast.Assign) or len(line.targets) != 1 or not isinstance(line.targets[0], ast.Name):
                raise ValueError("expected a rule")
            name = line.targets[0].id
            if name == "rank" and self.rank is None:
                self.rank = expression(line.value, RANK)
            elif name in ACTIONS:
                self.rules.append((name, expression(line.value, STATE)))
            else:
                raise ValueError("invalid rule")
        if self.rank is None:
            raise ValueError("missing rank")

    def score(self, obs):
        result = self.rank(obs)
        if not math.isfinite(result):
            raise ValueError("nonfinite policy result")
        return result

    def action(self, state, allowed):
        for name, test in self.rules:
            if name in allowed and test(state):
                return name
        return "finish"


def frozen():
    return Controller(Path(__file__).with_name("controller.policy").read_bytes())
