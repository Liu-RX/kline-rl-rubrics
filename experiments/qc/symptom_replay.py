"""Frozen pre/post symptom attribution. Does not mutate archived model judgments."""
from concurrent.futures import ThreadPoolExecutor
from .next100_rewards import D,read,save,load_rows
from .merge_match import audit
from . import eight_run as run
from kline.scoring.root_symptoms import collect,descriptions


def main():
    base=D/'p0'/'roots'
    run.OUT=audit.OUT=base
    run.configure()
    refs=load_rows('issues.csv')
    def check(k):
        d=read(D/'B/reviewed/results'/(k+'.json'))
        before=descriptions(d)
        d['rootSymptoms']=collect(d['ledger'])
        after=descriptions(d)
        assert before.keys()==after.keys()
        missing=[x for x in refs if x['key']==k and not x['B'] and x['group']=='明确']
        if missing and before!=after:
            matched=audit.align(k,[dict(why=x['issue']) for x in missing],before,after)
            rows=[dict(issue=r['issue'],num=r['num'],before=x,after=y) for r,(x,y) in zip(missing,matched)]
        else:rows=[]
        save(base/k/'result.json',dict(changed=before!=after,rows=rows,roots=d['rootSymptoms']))
        print(k,len(rows),flush=True)
    with ThreadPoolExecutor(32) as pool:list(pool.map(check,[x['key'] for x in load_rows('scores.csv')]))

# Separate negative control. Never change groups in a sealed judgment.
def candidates(d):
    """Restrict the second look to original cross-rubric merges with cited evidence."""
    grouped=collect(d['ledger'])
    out={}
    for paid,items in grouped.items():
        sources=[s for s in items if not s.get('stage')]
        if not paid.startswith('A') or len(sources)<2:continue
        hidden=[s for s in sources if s['source'].startswith('R') and s['ref']]
        if hidden:
            out[paid]=[{k:s[k] for k in ('source','level','why','review','ref')} for s in sources]
    return out


PROMPT="""审查已有的原子扣分根因分组，切勿评判新问题。每个键为实扣ID，其余行未另扣。仅当被合并的R行指向已有证据明确确认、具有独立受损对象且一次修复无法共同消除的不同缺陷时，输出应拆分的行。相同浮窗、同一边界留白不足导致的多个表现、同一标注、同一动作、不同视口或不同被遮对象均不足以拆分。复合行若混含已计分症状或与其他实扣重复则不拆。无法确定或仅轻微不影响使用一律保留合并。仅输出JSON {"split":[{"owner":"A编号","id":"R编号","why":"具体独立机制和不同修复"}]}，无则空数组。"""


def split_check():
    from .next100 import configure
    configure('B')
    run.api.home=D/'p0/split'
    def work(f):
        d=read(f)
        cs=candidates(d)
        if not cs or (run.api.home/f.name).exists():return
        run.api.worker.key,run.api.worker.seq=f.stem,0
        ans=run.api.ask(PROMPT,dict(groups=cs,paid=descriptions(d)))
        save(run.api.home/f.name,ans)
    with ThreadPoolExecutor(36) as pool:
        list(pool.map(work,(D/'B/reviewed/results').glob('*.json')))


if __name__=='__main__':
    main()
    split_check()
