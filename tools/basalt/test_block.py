import json,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
import study,bench,pilots
class Block(unittest.TestCase):
    def test_calendar(self):
        items=list(study.order())
        self.assertEqual(len(items),72)
        for seed in range(12,18):
            for t in (8192,88000):
                a,b=([m for r,s,p,n,m in items if r==rep and s==seed and n==t] for rep in (1,2))
                self.assertEqual(sorted(a),['intact','lossy','restore'])
                self.assertEqual(a,b[::-1])
    def test_fences(self):
        prompt,truth=study.i7.material(12,'start',8192,'intact')
        def grade(text,reason='stop'):
            return study.scores(dict(choices=[dict(finish_reason=reason,message=dict(content=text))]),truth,'intact')
        raw=json.dumps(truth)
        block=lambda s:'\x60\x60\x60json\n'+s+'\n\x60\x60\x60'
        self.assertTrue(grade(raw)['strict_answer'])
        self.assertFalse(grade(block(raw))['strict_ok'])
        self.assertTrue(grade(block(raw))['joint'])
        for text in (block(raw)+'.',block(raw)*2,block(raw[:-1]+',"pass":true}'),block(json.dumps(dict(truth,pass_=0))),block(json.dumps(dict(truth,margin_N=True)))):
            self.assertFalse(grade(text)['readable'])
        self.assertFalse(grade(block(raw),'length')['readable'])
        wrong=grade(block(json.dumps(dict(truth,margin_N=truth['margin_N']+1))))
        self.assertTrue(wrong['readable'])
        self.assertFalse(wrong['applied'])
    def test_monitor_matches_only_clean_pairs(self):
        import panel
        from tools.plan_monitor import public_state
        row=dict(task="Wind",clean=True,comparable=True,matched=True,
                 tokens=dict(input=500,cache=123,output=44))
        a=panel.trial(dict(row,arm="Base",label="a",score=0))
        b=panel.trial(dict(row,arm="Paged",label="b",score=.25,ref="a"))
        self.assertEqual(b["cached"],123)
        self.assertEqual(public_state(dict(runs=[a,b]))["runs"][1]["delta_pp"],25)
        c=panel.trial(dict(row,arm="Paged",label="c",score=.25,ref="a",matched=False))
        self.assertIsNone(c["inputs"])
        self.assertIsNone(public_state(dict(runs=[a,c]))["runs"][1]["delta_pp"])
    def test_reconciliation(self):
        with tempfile.TemporaryDirectory() as d,patch.object(bench,'run',Path(d),create=True),patch.object(bench,'rows',[dict(prompt_ms=30,decode_ms=10)],create=True):
            m=dict(since=3,requests=3,prompt=150,reused=12,written=72,prompt_ms=90,decode_ms=30)
            (Path(d)/'pilot.totals.json').write_text(json.dumps(m))
            (Path(d)/'server.out').write_text('[server] s1 done  pp=50/4c 0.0s  tg=24 200.0t/s\n'*3)
            r=dict(relay=2,http_errors=0,setup_relay=0,client_requests=2,client_ms=80)
            pilots.reconcile(r)
            self.assertTrue(r['matched'])
            self.assertEqual(r['model_s'],.08)
            self.assertEqual(r['tokens']['output'],48)
            for key in ('client_ms','http_errors','relay','client_requests'):
                bad={**r,key:9}
                pilots.reconcile(bad)
                self.assertFalse(bad['matched'])
            m['reused']=13
            (Path(d)/'pilot.totals.json').write_text(json.dumps(m))
            pilots.reconcile(r)
            self.assertFalse(r['matched'])
if __name__=='__main__':unittest.main()
