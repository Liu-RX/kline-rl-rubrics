from kline.legacy.render_probe import *
import json,statistics
from urllib.parse import quote

# Human comparison after blind judging. Never used in generation or scoring.
notes={
'10__r01':'漏判 · R10。首次悬停失败，拖动后才恢复。模型忽略了初始空读数和运行时报错。',
'10__r02':'规则缺口 · 回撤图绘制方向与文字解释矛盾，影响对风险的理解。',
'10__r03':'规则缺口 · BAC 水下天数为 110，正文却称超过 110。另有视觉扣分。',
'10__r04':'漏检 · 量柱坐标引用未定义，成交量仍可由浮窗取得。题面未硬性要求量柱。',
'10__r05':'误扣与漏判 · 已交付 data_daily.csv，题目未要求内嵌表格，R21、R22 限制过严。图例 undefined 漏检。',
'extra_K05__r03':'漏判 · R19。切周线后连续缩放，浮窗日期与明细分离。',
'extra_K05__r05':'观察 · 操作后明细短暂滞留，移动鼠标才刷新。',
'extra_K06__r02':'漏判 · R16。15 根阴线实际绘成灰色，坐标吻合无法证明颜色正确。',
'extra_K06__r04':'漏检 · 浮窗收益与摘要存在舍入偏差，标注重叠也未扣分。',
'extra_K06__r05':'观察 · 附加次深回撤结论依赖排名口径，题面未规定次深定义。',
'extra_K07__r04':'漏判 · 平盘量柱与蜡烛异色，缩略条覆盖日期。'}
def publish():
    blind={k:v for f in (BASE/'blind').glob('*.json') for k,v in read(f).items()}
    out=[]
    for q in held():
        rules=read(BASE/'rules'/(q['id']+'.json'))
        for r in q['runs']:
            t=r['run_id']
            j=read(BASE/'judge'/(t+'.json'))
            plots={f.stem:read(f) for f in (BASE/'held_geometry'/t).glob('*.json')}
            follow=BASE/'supplement'/(t+'.json')
            if follow.exists():plots['盲评后补测']=read(follow)
            assert len(j['rows'])==sum(map(len,rules.values()))
            out.append(dict(id=t,title={'01':'苹果','10':'JPM / BAC','K05':'光环新网','K06':'中金岭南','K07':'美年健康'}[q['id'].split('_')[-1]],
                            task=q['query'],rules=rules['objective']+rules['subjective'],blind=blind[t],plots=plots,
                            link=(DATA/'tasks'/t/'workspace'/r['pages'][0]).as_uri(),note=notes.get(t[6:],''),**j))
    assert len(out)==25
    print(statistics.mean(r['score'] for r in out),sum(r['score']==1 for r in out))
    (BASE/'dashboard/data.js').write_text('const data='+json.dumps(out,ensure_ascii=False)+';','utf8')


if __name__=='__main__':publish()
