"""Numerical and accounting controls for the read-only development comparison."""
from decimal import Decimal
import unittest

from tools import heat_audit as heat


def example():
    hourly = [{"A":"hours","C":"chiller kW","D":"fan kW","E":"pump kW","F":"total kW"},
              {"A":"10","C":"2","D":"1","E":"1","F":"4"},
              {"A":"20","C":"3","D":"1","E":"1","F":"5"}]
    annual = [{"A":"name","B":"value"}]
    for key,value in zip(("chiller","fan","pump","plant"),("80","30","30","140")):
        annual.append({"A":f"annual {key} energy kWh","B":value})
    return [hourly,annual]


class Energy(unittest.TestCase):
    def test_consistency_and_independent_agreement_are_different(self):
        book = heat.reconcile(example())
        self.assertEqual(book[0],Decimal("140"))
        self.assertEqual(book[1]["annual_residual_pct"],0)
        items = {"first":dict(declared_kwh=140,kwh=100)}
        diagnostic = heat.associate([book],items)[0]
        self.assertEqual(diagnostic["declared_vs_recomputed_pct"],40)
        self.assertEqual(diagnostic["workbook"]["max_power_residual_pct"],0)
        self.assertIsNone(heat.associate([book,book],items)[0]["workbook"])
        items["second"] = items["first"]
        self.assertIsNone(heat.associate([book],items)[0]["workbook"])

    def test_power_error_survives_annual_self_check(self):
        tabs = example()
        tabs[0][1]["C"] = "3"
        _,data = heat.reconcile(tabs)
        self.assertEqual(data["max_power_residual_pct"],25)
        self.assertEqual(data["annual_residual_pct"],0)
        self.assertGreater(data["max_component_residual_pct"],0)

    def test_reject_ambiguous_units_formula_or_time(self):
        for i,row,col,v in ((0,0,"F","total W"),(0,1,"C",None),(0,2,"A","-1"),
                            (1,1,"B","nan"),(1,4,"A","annual plant kW")):
            data = example()
            data[i][row][col] = v
            with self.assertRaises(ValueError):
                heat.reconcile(data)
        with self.assertRaises(ValueError):
            heat.reconcile(example()*2)


class Accounting(unittest.TestCase):
    def setUp(self):
        self.report = dict(valid=1,items={
            "first":dict(families={"a":True,"b":False},p=.5,passed=1,G=0,O=0),
            "second":dict(families={"a":True,"b":True},p=1.,passed=2,G=0,O=0)},
            register=dict(missing_hard_binding=["binding"],n_rows=1,wrong_rows=0,
                          recall_hard=.5,recall_all=.5))
        self.paper = dict(items=2,reward=.1,note="forfeit_ids=['binding'] uncounted=['a']")

    def test_closed_gates_count_only_earned_observations(self):
        stats,labels = heat.score_items(self.report,self.paper,.1)
        self.assertEqual((stats["credited"],stats["withheld"],stats["failed"]),(1,2,1))
        self.assertEqual(stats["closed_gate_registration_pp"],20)
        self.assertEqual(heat.compare(labels,labels),{"UU":2,"FF":1,"PP":1})
        with self.assertRaises(ValueError):
            heat.compare(labels,{"different":{}})

    def test_deny_broken_reward_or_note(self):
        for change in (dict(reward=.2),dict(note=""),dict(note="forfeit_ids=[] uncounted=['a']")):
            with self.assertRaises(ValueError):
                paper = dict(self.paper,**change)
                heat.score_items(self.report,paper,paper["reward"])

    def test_embedded_exit_marker_is_not_status(self):
        step = {"step_id":1,"observation":{"results":[{"content":"exit_code=0\nexit_code=1"}]}}
        self.assertEqual(heat.execution([step])["nonzero"],0)
