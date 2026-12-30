"""Frozen V1 query-specific rubrics for both evaluation arms."""
from .sample import D,PREV,read,save,ROOT
from experiments.human import generate as gen
from concurrent.futures import ThreadPoolExecutor
import kline.generation.generate_kline_rubrics_llm as g

OUT=D/'full'
def samples():
    for base in [D/'replay',D]:
        for key,rel in read(base/'inputs.json').items():
            if base==D and int(key[1:])<2:continue
            yield key,base,base/rel

def prepare(job):
    key,base,page=job
    spec=OUT/'rules'/f'{key}.json'
    if spec.exists():return
    query=(base/'samples'/page.relative_to(base).parts[1]/'query.txt').read_text()
    f=OUT/'queries'/f'{key}.txt'
    f.write_text(query)
    if base==D:
        retry=(OUT/'new'/f'{key}.json').exists()
        guidance=' 题面未明确要求比较价格收益和含息收益时，不要额外引入含息、股息调整收益，连否定性说明也不要。若无需交互，只按可见性验收。分解时同类指标合并，最多16组，每组最多80字，避免长篇推理。' if retry else ''
        gen.run(('new',f),model='qwen4-max',guidance=guidance)
        data=read(OUT/'new'/f'{key}.json')
    else:
        assert (PREV/'queries'/f.name).read_text().strip()==query.strip()
        path=PREV/'fixed'/f'{key}.json'
        data=read(path if path.exists() else PREV/'new'/path.name)
    if not data['draft']:raise ValueError('empty draft')
    cards={x['id']:x for x in read(ROOT/'resources/kline_rubric_knowledge.json')['cards']}
    office,reward=g.build_outputs(key,query,data['draft'],g.financial_checks(query,cards))
    dims={i['office_index']:i['dimension'] for i in reward['items']}
    rules={'objective':[],'subjective':[]}
    for i,r in enumerate(office['rubrics_optimized']):
        rules['subjective' if dims.get(i)=='visual' else 'objective'].append(r['item']+'。'+r['anchors'])
    save(spec,dict(id=key,query=query,agentSpec=rules))
    print(key,'ready',flush=True)

if __name__=='__main__':
    gen.D=OUT
    (OUT/'queries').mkdir(parents=True,exist_ok=True)
    def task(j):
        try:prepare(j)
        except Exception as e:print(j[0],type(e).__name__,str(e)[:55],flush=True)
    with ThreadPoolExecutor(8) as pool:list(pool.map(task,samples()))
