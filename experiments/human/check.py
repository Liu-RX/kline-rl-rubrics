from .sample import D,ROOT,re
from kline.scoring.atomic import read,save
import kline.generation.generate_kline_rubrics_llm as g

def verify():
    cards={r['id']:r for r in read(ROOT/'resources/kline_rubric_knowledge.json')['cards']}
    for f in sorted((D/'fixed').glob('*.json')):
        x=read(f)
        q=(D/'queries'/f.with_suffix('.txt').name).read_text()
        rules=g.financial_checks(q,cards)
        bare,_=g.build_outputs(f.stem,q,x['draft'])
        final,reward=g.build_outputs(f.stem,q,x['draft'],rules)
        out=final['rubrics_optimized']
        assert [t['item'] for t in bare['rubrics_optimized']]==[t['item'] for t in out]
        save(D/'check'/f.name,final)
        print(f.stem,len(out),[(c['id'],[i for i,r in enumerate(out,1) if c['rule'] in r['anchors']]) for c in rules])
        for i,r in enumerate(out,1):
            if re.search('模拟|未来|放量|量价',str(r)):print(i,r['item'][:40])
if __name__=='__main__':verify()
