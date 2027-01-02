"""Independent point checks never certify the full demand series."""
from dataclasses import replace
from unittest import TestCase

from tools import point_probe as probe


class PointControls(TestCase):
    def setUp(self):
        self.points,self.source,_ = next(probe.cases())

    def read(self,source,points=None,**kwargs):
        points = points or self.points
        chosen = probe.choose(points,6,"ordinary")
        return probe.observe(points,chosen,source,kwargs.get("authority",probe.AUTHORITY),
                             kwargs.get("scope","device"),kwargs.get("revision","R1"))

    def test_scope_age_and_untrusted_changes(self):
        r = self.read(self.source)
        self.assertEqual(r.current(self.points,probe.AUTHORITY),"agree")
        self.assertEqual(r.current(self.points[::-1],probe.AUTHORITY),"stale")
        self.assertEqual(r.current(self.points,"different"),"stale")
        self.assertEqual(self.read(self.source,scope="other").result,"unknown")
        self.assertEqual(self.read(self.source,revision="R2").result,"unknown")
        self.assertEqual(self.read(self.source,authority=None).result,"unknown")
        self.assertEqual(self.read(None).result,"unknown")
        points,copy,_ = list(probe.cases())[-1]
        self.assertEqual(self.read(copy,points).result,"unknown")

    def test_require_exact_and_unique_match(self):
        for rows in (((2,1000,"Wh"),),((2,1000,"W"),(2,1,"kW")),((3,1000,"W"),)):
            s = replace(self.source,rows=rows)
            self.assertEqual(self.read(s,authority=probe.digest(s)).result,"unknown")
        self.assertEqual(self.read(self.source,self.points*2).result,"unknown")
        self.assertIsNone(probe.choose(self.points,1,"ordinary"))

    def test_peak_only_misses_ordinary_and_converse(self):
        for points,source,truth in list(probe.cases())[:4]:
            for rule,demand in (("peak",9),("ordinary",2)):
                p = probe.choose(points,6,rule)
                obs = probe.observe(points,p,source,probe.AUTHORITY,"device","R1")
                self.assertEqual(obs.result,"disagree" if truth[demand] else "agree")

    def test_unconditional_accounting(self):
        rows = probe.evaluate()
        for k,v in rows.items():
            self.assertEqual(v["cases"],5)
            self.assertEqual(v["attempts"],5)
            self.assertEqual(v["defects"],6)
            self.assertEqual(v["missed"]+v["detected"],6)
            self.assertEqual(v["false_alarms"],0)
            self.assertEqual(v["unresolved"],1 if k.endswith("_with") else 5)
