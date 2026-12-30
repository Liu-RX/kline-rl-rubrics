"""Read-only join of instrument results with the prior evaluation."""
from collections import Counter
from html import escape
from pathlib import Path
from .validity_replay import OUT,DEST,read
from .impact import finish_measurements
from kline.scoring.tool_validity import annotate

def report():
    results=[]
    stats=Counter()
    for k,p in read(OUT/'pages.json').items():
        d=read(DEST/k/'result.json')
        if d.get('error'):raise ValueError((k,d['error']))
        previous=read(OUT/'revised/results'/(k+'.json'))
        finish_measurements(previous['impact'],None,None)
        interaction=previous['impact']['coverage']['interactionMeasurement']
        a=d['coverage']['overlayMeasurement']
        review=a.get('review',{})
        prior=any(f['code']=='overlay' for f in previous['confirmed'])
        now=any(f['code']=='overlay' for f in d['findings'])
        calls=read(OUT/'runs'/k/'decision.json')['log']
        ops=[annotate(z['call'],z['result'])['validity']['status']
             for z in calls if z['call'].get('tool')=='calculate']
        stats.update('calculate_'+op for op in ops)
        stats['old']+=prior
        stats['new']+=now
        stats['changed']+=prior!=now
        stats['partial']+=a['fallback']
        state=review.get('status','none')
        stats[state]+=1
        stats['error']+=bool(review.get('error'))
        label={'candidate':'补查发现线索','clear':'截图未见严重遮挡','unverified':'截图无法核实','none':'专项已确认' if now else '计数未触发'}[state]
        images=''.join(f'<a target="_blank" href="{k}/{name}.jpg"><img src="{k}/{name}.jpg" loading="lazy"></a>'
                       for name in ['start',*a.get('frames',{})] if (DEST/k/(name+'.jpg')).exists())
        marks=a.get('baseline',{})
        text=' / '.join('可测' if a['status'][key]=='measured' else '未核实' for key in ('candles','lost'))
        msg=escape(review.get('why',''))
        actions='，'.join(f'{key} {ops.count(key)}' for key in sorted(set(ops))) or '未调用'
        results.append((state!='candidate',not now,k,f"""<article><h3>{escape(p['query'])}</h3>
        <b>{label}</b>　蜡烛 / 量柱　{text}　·　柱体候选 {marks.get('bars','—')}　规则序列 {marks.get('regular','—')}
        <p>{'，'.join(a['reasons'])}</p><p>{msg}</p>{images}
        <p>原始调用回放　{actions}　平移 {interaction['pan']}　框选 {interaction['brush']}</p>
        <a href="{k}/result.json">测量记录</a>　<a href="../index.html#{k}">原始产物及评分</a></article>"""))
    print(stats)
    page=f"""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>工具有效性回归</title>
    <style>body{{font:16px/1.65 system-ui;background:#edf2f6;margin:32px auto;max-width:1100px;color:#193347}}article{{background:white;padding:20px;margin:14px 0;border-radius:12px}}img{{width:24%;margin:0 .4%}}b,a{{color:#006655}}h3{{font-size:17px}}</style>
    <h1>工具有效性回归 · {len(results)} 份</h1>
    <p>浮窗计数不完整 {stats['partial']} 份，专项确认 {stats['new']} 份，原命中变化 {stats['changed']} 份。
    截图补查发现 {stats['candidate']} 份线索，{stats['clear']} 份未见严重遮挡，{stats['unverified']} 份未核实。</p>
    <p>候选计数仅用于诊断。补查线索未进入扣分。点击缩略图查看原图。金融调用及交互状态由历史日志回放，未重新运行主 Agent。</p>"""
    (DEST/'index.html').write_text(page+''.join(row[-1] for row in sorted(results))+'</html>')

if __name__=='__main__':report()
