"""Generated fixtures only. An energy balance cannot validate a hidden model."""
from decimal import Decimal as D
from unittest import TestCase

from tools import balance_audit as audit
from tools.heat_audit import reconcile


def example():
    labels = ["Wet bulb F","Dry bulb F","Hours","Load tons","CW flow gpm",
              "Airflow ratio","Fan PLR","Range F","CWS F","CWR F",
              "Chiller kW","Fan kW","Pump kW","Total kW","Makeup gpm"]
    def row(v):
        return {chr(65+i):str(n) for i,n in enumerate(v)}
    series = [row(labels),row([41,59,10,10,100,1,1,9,50,59,5,1,2,8,2]),
              row([50,68,20,10,100,1,1,9,59,68,6,1,2,9,4])]
    water = [row(["annual "+k+" kgal",v]) for k,v in
             zip(audit.WATER_FIELDS,[3,1,2,6])]
    energy = [row(["annual "+k+" kWh",v]) for k,v in
              zip(audit.COMPONENTS,[170,30,60,260])]
    energy.append(row(["peak demand kW",9]))
    return [series,water,energy]


class Balance(TestCase):
    def test_peak_load_can_have_little_influence_on_annual_total(self):
        points,summary = audit.parse(example())
        points[0]["load"] = D("15")
        summary.update(design=D("10"))
        result = audit.energy_bounds(points,summary)
        self.assertEqual(result,audit.energy_bounds(points[::-1],summary))
        self.assertAlmostEqual(result["probes"]["peak_load_share_pct"],100*80/260)
        self.assertAlmostEqual(result["probes"]["ordinary_share_pct"],100*180/260)
        self.assertEqual(result["upper_reduction_pct_by_count"],[0,100*180/260,100])
        del summary["design"]
        self.assertIsNone(audit.energy_bounds(points,summary)["probes"]["ordinary_share_pct"])
        points[0]["load"] = points[1]["load"]
        summary.update(design=D("1"))
        self.assertAlmostEqual(audit.energy_bounds(points,summary)["probes"]["peak_load_share_pct"],
                               100*180/260)

    def test_sparse_bound_agrees_with_all_subsets(self):
        from itertools import combinations
        points,summary = audit.parse(example())
        points = points+[dict(points[1],hours=D("4")),dict(points[0],hours=D("0"))]
        energy = [p["hours"]*p["total"] for p in points]
        summary["annual_energy"] = sum(energy)
        curve = audit.energy_bounds(points,summary)["upper_reduction_pct_by_count"]
        for k in range(len(points)+1):
            exact = max(sum(sample) for sample in combinations(energy,k))
            self.assertAlmostEqual(curve[k],float(100*exact/sum(energy)))

    def test_reduction_bounds_count_only_the_affected_terms(self):
        points,summary = audit.parse(example())
        points[1]["load"] = D("12")
        summary["design"] = D("11")
        summary["capacity"] = D("15")
        bound = audit.energy_bounds(points,summary)
        self.assertAlmostEqual(bound["periods"]["design"]["reduction_bound_pct"],100*180/260)
        self.assertAlmostEqual(bound["channel_reduction_bound_pct"]["pump"],100*60/260)
        self.assertEqual(bound["periods"]["capacity"]["reduction_bound_pct"],0)
        points[0]["pump"] += D("1")
        changed = audit.energy_bounds(points,summary)
        self.assertGreater(changed["periods"]["design"]["reduction_bound_pct"],
                           bound["periods"]["design"]["reduction_bound_pct"])
        self.assertIsNone(audit.energy_bounds(points,{}))
        points[0]["pump"] = D("-1")
        self.assertIsNone(audit.energy_bounds(points,summary))

    def test_nominal_is_not_a_governing_limit(self):
        rows,summary = audit.parse(example())
        summary.update(capacity=D("9"))
        x = audit.exposure([(rows,summary),(rows,dict(summary,capacity=D("12")))])
        self.assertEqual(x["capacity"]["in_any"],2)
        self.assertEqual(x["capacity"]["in_all"],0)
        self.assertEqual(x["capacity"]["alternatives"][0]["hours_pct"],100)
        self.assertIsNone(audit.exposure([(rows*2,summary)]))
        self.assertIsNone(audit.design_closure(summary))
        summary.update(designwetbulbf=41,cwsf=50,cwrf=59,rangef=9,approachf=9)
        self.assertEqual(audit.design_closure(summary)["flags"],0)
        summary["cwsf"] += 1
        self.assertEqual(audit.design_closure(summary)["flags"],2)

    def test_same_evidence_after_transform(self):
        a,b = example(),example()
        for k in "ABHIJ":
            b[0][0][k] = b[0][0][k][:-1]+"C"
            for r in b[0][1:]:
                r[k] = str((D(r[k])-(0 if k=="H" else 32))/D("1.8"))
        for k in "EO":
            b[0][0][k] = b[0][0][k][:-1]+"h"
            for r in b[0][1:]:
                r[k] = str(int(r[k])*60)
        for k in "KLMN":
            b[0][0][k] = b[0][0][k].replace("kW","W")
            for r in b[0][1:]:
                r[k] = str(int(r[k])*1000)
        b[0][1:] = reversed(b[0][1:])
        x,y = audit.parse(a),audit.parse(b)
        check = audit.compare(x[0],y[0])
        self.assertEqual(check["same_observed_controls"],2)
        self.assertTrue(check["same_schedule"])
        self.assertEqual(audit.within(*x),audit.within(*y))
        self.assertEqual(audit.within(*x)["makeup_flags"],0)

    def test_detect_independent_and_linked_defects(self):
        for k,value,expected in (("J","60","range_flags"),("O","3","makeup_flags"),
                                 ("C","13","makeup_flags")):
            tabs = example()
            tabs[0][1][k] = value
            self.assertEqual(audit.within(*audit.parse(tabs))[expected],1)
        tabs = example()
        tabs[1][1]["B"] = "2"
        self.assertEqual(audit.within(*audit.parse(tabs))["makeup_flags"],1)

    def test_correlated_power_error_escapes_closure(self):
        a,b = example(),example()
        b[0][1].update(K="7",N="10")
        for index,v in ((0,190),(3,280),(4,10)):
            b[2][index]["B"] = str(v)
        for tabs in (a,b):
            self.assertEqual(reconcile(tabs)[1]["annual_residual_pct"],0)
            result = audit.within(*audit.parse(tabs))
            self.assertEqual(result["makeup_flags"]+result["range_flags"],0)
        # Independent synthetic law for this fixture only. It has no observational
        # support in the real archive and must not be applied there.
        def wrong(tabs):
            return sum(p["chiller"] != (p["wet"]-41)/9 + 5 for p in audit.parse(tabs)[0])
        self.assertEqual((wrong(a),wrong(b)),(0,1))
        comparison = audit.compare(audit.parse(a)[0],audit.parse(b)[0])
        self.assertEqual(comparison["differing_given_controls"]["chiller"],1)

    def test_ambiguous_and_incomplete_data(self):
        for change in ("range k","kWh",None):
            tabs = example()
            tabs[0][0]["H"] = change
            with self.assertRaises(ValueError):
                audit.parse(tabs)
        tabs = example()
        tabs[0][0]["P"] = "Range C"
        with self.assertRaises(ValueError):
            audit.parse(tabs)
        tabs = example()
        tabs[0][1]["O"] = None
        with self.assertRaises(ValueError):
            audit.parse(tabs)
        tabs = example()
        del tabs[1][0]
        with self.assertRaises(ValueError):
            audit.parse(tabs)
        tabs = example()
        rows = audit.parse(tabs)[0]
        result = audit.compare(rows+rows,rows)
        self.assertFalse(result["same_schedule"])
        self.assertEqual(result["unique_common"],0)
        self.assertEqual(result["same_observed_controls"],0)

    def test_weather_alignment_preserves_changes_in_service(self):
        first = audit.parse(example())[0]
        sa,sb = {"design":D("10")},{"design":D("15")}
        first[1]["load"] = D("20")
        same = audit.service(first,list(reversed(first)),sa,sa)
        self.assertTrue(same["same_bins"] and same["compatible_scale"])
        self.assertEqual(same["different_load_hours"],0)
        scaled = [dict(p,load=p["load"]*D("1.5")) for p in first]
        changed = audit.service(first,scaled,sa,sb)
        self.assertEqual(changed["annual_load_hours_delta_pct"],50)
        self.assertEqual(changed["declared"]["design"]["scaled_matches"],2)
        self.assertTrue(changed["compatible_scale"])
        scaled[1]["load"] = D("25")
        self.assertFalse(audit.service(first,scaled,sa,sb)["compatible_scale"])
        duplicates = audit.service(first*2,scaled,sa,sb)
        self.assertEqual(duplicates["duplicate_rows"],[4,0])
        self.assertIsNone(duplicates["compatible_scale"])
        for field in ("hours","dry"):
            b = [dict(p) for p in first]
            b[0][field] += 1
            partial = audit.service(first,b,sa,sb)
            self.assertFalse(partial["same_bins"])
            self.assertEqual(partial["unique_common"],1)
            self.assertIsNone(partial["compatible_scale"])
