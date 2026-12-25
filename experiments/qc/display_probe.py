"""Opt-in pair replay. Keep old scores and the eight-slot denominator frozen."""
from .human_pairs import HOME, ROOT, pairs, read, save, api, Services, grade, review
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = HOME/'display'
RULES = {
    'clarity': '图表清晰度。对比默认视图中图内日期、价格刻度、图例数字和图外同尺寸文字的笔画边缘。局部持续发虚、重影或明显低分辨率拉伸，尚能读为0.5，关键数值无法辨认为0。指出具体位置和对照。字小、颜色浅、拥挤、截图整体压缩、单根细线抗锯齿不算模糊。',
    'fill': '蜡烛实体填充。按本次质检要求，除题面明确指定空心样式外，涨跌双方非平盘实体均应填色。对照多根足够宽且有高度的蜡烛，明确检查轮廓内部是否透出背景或网格。即使配色一致，单侧系统性空心也记0.5，实体整体缺失致开收无法辨识记0。说明哪侧、位置及可见依据。排除十字星、极窄实体、光标高亮及量柱。'
}

def run(job):
    key, query = job
    api.worker.key, api.worker.seq = key, 0
    base, dest = HOME/'evidence'/key, OUT/key
    shots = {s['id']:s['action'] for s in read(base/'primary.json')['shots']}
    images = {i:base/(a['shot']+'.jpg') for i,a in shots.items()}
    events = [dict(id=i,call=shots[i],result=dict(image=f.name)) for i,f in images.items()]
    raw, checked = dest/'primary.json', dest/'review.json'
    if not raw.exists():
        grade(api.ask, query, RULES, events, base, [], 2, raw)
    props = [dict(rule=i,why=r[1],ref=r[2],action=shots[r[2]])
             for i,r in enumerate(read(raw)['rows'],1) if r[0]<1]
    if not checked.exists():
        review(api.ask,query,list(RULES.values()),props,images,checked)

def retry(job):
    for _ in range(2):
        try:
            return run(job)
        except Exception as e:
            print('error',job[0],type(e).__name__,flush=True)
    return job[0]

if __name__ == '__main__':
    api.model='gemini-3.8-flash'
    api.home=OUT
    cfg=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text().splitlines() if x.startswith('model_'))
    api.client=Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    jobs=[(p[f],p['题面预览']) for p in pairs()
          if all((HOME/'results'/(p[t]+'.json')).exists() for t in ('pass_id','fail_id'))
          for f in ('pass_id','fail_id')]
    with ThreadPoolExecutor(5) as pool:
        failed=list(filter(None,pool.map(retry,jobs)))
    if failed: raise SystemExit(f'{len(failed)} failed')
