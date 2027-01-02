"""Synthetic tool histories. Use the lab implementation with no model or grader."""
import os,sys,re,json,asyncio,hashlib
from pathlib import Path
from types import SimpleNamespace as Obj
from decimal import Decimal
from dataclasses import dataclass,replace
from collections import Counter
from recovery_rule import recover
here=Path(__file__).resolve().parent
os.environ.update(COMPACT_AT_TOKENS='90000',MAX_OUTPUT_TOKENS='32000',PLE_POLICY='verify',PLE_REGISTER='0',PLE_STRICT='0',PLE_SOURCE_INDEX='off')
sys.path[:0]=[str(here.parents[1]/'entry'),str(here/'kit')]
import serve,i7
@dataclass(frozen=True)
class Record:
    scope:str
    version:str
    confirmed:bool
    source:str
    start:int
    end:int
def independent_question(text,load):
    pattern=r'^Approved replacement for BAY-A\. Revision (\w+) supersedes F03\. Upper service load ([\d.]+) kN inclusive\.$'
    matches=re.findall(pattern,text,re.M)
    if len(matches)!=1:return None
    rev,limit=matches[0]
    n=Decimal(limit)*1000
    return dict(revision=rev,limit_N=int(n),margin_N=int(n-load),**{'pass':load<=n})
async def case(depth,seed,late,arm):
    prompt,truth=i7.material(seed,'middle',8192,'intact')
    line=next(l for l in prompt.splitlines() if l.startswith('Approved replacement'))
    load=int(re.search(r'is (\d+) N',prompt)[1])
    version=re.search(r'Revision (\w+)',line)[1]
    prefix=('note '* (5500 if late else 8))+'\n'
    source=(prefix+line+'\n').ljust(29000,'x')
    r=Record('A',version,True,source,len(prefix),len(prefix)+len(line))
    stale=replace(r,version='F03',source=source.replace(version,'F03'))
    other=replace(r,scope='B',source=source.replace('BAY-A','BAY-B'))
    records=[stale,other,r] if seed%2 else [r,other,stale]
    agent=serve.Agent(Obj(time_left=lambda:600))
    agent.context_window=131072
    agent.messages=[dict(role='system',content='synthetic'),dict(role='user',content='study')]
    # Supply a history just over the actual compaction threshold at each depth.
    # First observation read, last observation unread. No single tool exceeds 30k.
    width=round((364000-29000)/(depth-1))
    for j in range(depth):
        a=max(1,width-29000) if j else 1
        agent.messages.extend([dict(role='assistant',content='a'*a),dict(role='tool',content=source if not j else 'b'*(width-a))])
    agent.prompt_tokens=agent.estimate_prompt_tokens()
    before=agent.prompt_tokens
    assert before>agent.compact_at()==90000 and len(agent.unread())==1
    assert await agent.compact(force=True)
    assert agent.prompt_tokens<90000 and len(agent.messages)==2+2*depth
    visible=agent.messages[3]['content']
    assert visible.startswith(source[:400]) and len(visible)<600
    assert (line in visible)==(not late)
    # No grade, expected decision, fixture name, or truth record enters the edit.
    extra=recover(records,'A',version,visible,192) if arm=='restore' else None
    view=visible+('\n'+extra if extra else '')
    answer=independent_question(view,load)
    adverse=0
    if late and arm=='restore':
        controls=[([],192),([replace(r,confirmed=False)],192),([r,r],192),([other],192),([stale],192),([r],1)]
        adverse=sum(recover(c,'A',version,visible,budget) is not None for c,budget in controls)
    return dict(depth=depth,seed=seed,position='removed' if late else 'visible',arm=arm,original_estimate=before,compacted_estimate=agent.prompt_tokens,retained=line in visible,recovered=bool(extra),added_bytes=len((view[len(visible):]).encode()),complete=answer is not None,correct=answer==truth and line in view.splitlines(),wrong=answer is not None and answer!=truth,guard_tests=6 if late and arm=='restore' else 0,guard_fail=adverse)
async def main():
    assert i7.digest(here/'recovery_rule.py')=='7da3c5b1624ea536bc4f43ea73691e5faf134ef7a9551b2d357afdfcd42d45eb'
    rows=[await case(d,s,t,a) for d in (10,25,50,100) for s in range(8) for t in (False,True) for a in ('off','restore','removed')]
    for i in range(0,len(rows),3):
        x,y,z=rows[i:i+3]
        assert x==dict(z,arm='off')
        if x['retained']:assert x==dict(y,arm='off')
    print(Counter((r['position'],r['arm'],r['correct']) for r in rows))
    print('Negative controls',sum(r['guard_tests'] for r in rows),'false restorations',sum(r['guard_fail'] for r in rows),'incorrect',sum(r['wrong'] for r in rows))
    print('Max additional bytes',max(r['added_bytes'] for r in rows))
    if len(sys.argv)>1:
        with Path(sys.argv[1]).open('x') as f:json.dump(rows,f)
if __name__=='__main__':asyncio.run(main())
