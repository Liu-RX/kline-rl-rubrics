"""Evaluate blind predictions after the runs. Never import labels in the judge."""
import json
from collections import Counter
from decimal import Decimal as D,ROUND_HALF_UP
from html import escape as h
import re
from .jinrong import BASE,DIMS,save


def read(p):
    return json.loads(p.read_text())


def returns(key):
    """Flag missing agreement, never infer correctness from a stray percentage."""
    import csv
    folder=BASE/'blind'/key
    if not (folder/'market.csv').exists():
        return '无可用底稿'
    with (folder/'market.csv').open() as f:
        data=list(csv.DictReader(f))
    first,last=D(data[0]['close']),D(data[-1]['close'])
    pct=(last/first-1)*100
    text=(folder/'answer.txt').read_text().replace('−','-').replace('％','%')
    matches=[]
    for token in re.findall(r'[-+]?\d+(?:\.\d+)?(?=\s*%)',text):
        val=D(token)
        if pct.quantize(D(1).scaleb(val.as_tuple().exponent),rounding=ROUND_HALF_UP)==val:
            matches.append(token+'%')
    status='答复中有同值，仍须核对语义' if matches else '未找到相符百分数，复核首日基准和网页'
    return f"{data[0]['date']} 收 {first} → {data[-1]['date']} 收 {last}，复算 {pct:.4f}%。{status}"


def decision(key):
    for folder in ['complete_retry','complete','assets','retry','runs']:
        f=BASE/'next'/folder/key/'decision.json'
        if f.exists():
            return f
    raise ValueError('missing decision '+key)


def render():
    labels=read(BASE/'private/labels.json')
    chunks=['''<!DOCTYPE html><html lang="zh-CN"><meta charset=utf-8>
    <title>真实交付复核 · K线 V2</title>
    <style>body{margin:3% auto;max-width:1160px;padding:0 4%;font:16px/1.65 system-ui;color:#162e42}
    summary{cursor:pointer;padding:12px;background:#edf4f4}details{margin:12px 0}
    table{border-collapse:collapse;width:100%}td,th{padding:7px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}
    th{background:#f3f6fb}tr.flag{background:#fff2e1}small{color:#436579}a{color:#06606a}
    </style><h1>真实交付复核 · K 线 V2</h1>
    <p>人工标签只用于事后对照。主评均分按非来源项计算，有未决项则暂缓。底稿来自交付工作目录，无法证明外部行情真实。视觉专项按八个字段另行盲判，未写入奖励。单次操作未命中或坐标越界的扣分保留为未决，重测结果单列，等待裁决。点击展开证据。</p>''']
    totals={}
    for split,title in [('dev','开发组'),('holdout','预留组')]:
        parts=[]
        counts=Counter()
        for q in read(BASE/(split+'.json')):
            key=q['id']
            file=decision(key)
            report=read(file)
            from .consistency import check
            from .judge import aggregate
            check(report['rows'],read(file.with_name('trace.json'))['log'],(BASE/'blind'/key/'answer.txt').read_text())
            rerun=BASE/'next/interaction_review'/key/'decision.json'
            if rerun.exists():
                second=read(rerun)
                if second['version']!=report['version']:
                    raise ValueError('different review rules')
                candidates={i['id']:i for i in second['rows']}
                for row in report['rows']:
                    if row['ref'] not in ('V2','V3') or row.get('original_score')!=0:
                        continue
                    fresh=candidates[row['id']]
                    row.update(recheck_score=fresh['score'],recheck_reason=fresh['why'])
                    row['why']+='。独立重测 '+str(fresh['score'])+'，'+fresh['why']
            report.update(aggregate(report['rows']))
            save(BASE/'checked'/(key+'.json'),dict(source=str(file.relative_to(BASE)),**report))
            spec=read(BASE/'next/final'/(key+'.json'))
            if spec['version']!=report['version']:
                raise ValueError('stale results')
            obs=read(BASE/'visual'/key/'observations.json')
            visual=read(BASE/'visual'/key/'visual.json')['checks']
            human=labels[key]
            active=[i for i in report['rows'] if i['kind']!='trace']
            known=sum(i['score'] is not None for i in active)
            counts.update(items=len(active),known=known,full=int(report['mean'] is not None))
            detected=any(v[0]=='fail' for v in visual.values())
            verdict='fail' if detected else 'unknown' if any(v[0]=='unknown' for v in visual.values()) else 'pass'
            counts[human['result']+'_'+verdict]+=1
            mean='暂缓' if report['mean'] is None else f"{report['mean']:.1%}"
            parts.append(f'''<details><summary>{h(key)}　主评 {mean}　已判 {known}/{len(active)}　人工 {human["result"]}　视觉专项 {verdict}</summary>
            <p>{h(q['query'])}</p><small>主评记录 {file.parent.parent.name} · {len(report['failed_gates'])} 个核心项为零</small>''')
            if any(i['ref']=='M1' for i in active):
                parts.append('<p>首末收盘检查 · '+h(returns(key))+'</p>')
            parts.append(f'<a href="checked/{key}.json">已校验判分</a>　<a href="next/final/{key}.json">规则</a>　')
            for i in read(file.with_name('trace.json'))['log']:
                if 'image' in i.get('result',{}):
                    link=file.parent.relative_to(BASE)/i['result']['image']
                    parts.append(f'<a href="{link}">主评图 {i["id"]}</a>　')
            if rerun.exists():
                for e in read(rerun.with_name('trace.json'))['log']:
                    if 'image' in e.get('result',{}):
                        link=rerun.parent.relative_to(BASE)/e['result']['image']
                        parts.append(f'<a href="{link}">复核图 {e["id"]}</a>　')
            parts.append('<h3>五张专项截图</h3>')
            for pos,n in enumerate(obs['ids'],1):
                name=obs['log'][n-1]['result']['image']
                parts.append(f'<a href="visual/{key}/{name}">图 {pos}</a>　')
            parts.append('<table><tr><th>字段</th><th>人工</th><th>专项</th><th>专项理由与图号</th></tr>')
            for d in DIMS:
                s,why,ids=visual[d]
                actual='fail' if 'fail' in human[d] else human[d]
                if actual=='fail':
                    counts['human_flags']+=1
                    counts['matched_flags']+=int(s=='fail')
                counts['visual_flags']+=int(s=='fail')
                style='flag' if s!=actual else ''
                if d=='edge_clipping' and s=='fail':
                    why+='【候选】请区分滚动视口边缘与元素自身截断，未滚动复验前不扣分。'
                parts.append(f'<tr class="{style}"><td>{d}</td><td>{h(human[d])}</td><td>{s}</td><td>{h(why)} {ids}</td></tr>')
            parts.append('</table><h3>主评明细</h3><table><tr><th>维度</th><th>条目</th><th>得分</th><th>判据和理由</th></tr>')
            for i in report['rows']:
                score='未决' if i['score'] is None else str(i['score'])
                style='flag' if i['score']!=1 else ''
                parts.append(f'''<tr class="{style}"><td>{i['dimension']}</td><td>{h(i['ref'])}</td>
                <td>{score}</td><td>{h(i['statement'])}<br><small>{h(i['why'])}</small></td></tr>''')
            parts.append('</table></details>')
        totals[split]=dict(counts)
        chunks.append(f"""<h2>{title}</h2><p>主评已判 {counts['known']}/{counts['items']} 项，{counts['full']} 份可算均分。
        视觉专项命中人工问题页 {counts['fail_fail']}/3，另提示人工通过页 {counts['pass_fail']}/3。
        逐字段命中 {counts['matched_flags']}/{counts['human_flags']}，共报 {counts['visual_flags']} 项。</p>""")
        chunks.extend(parts)
    save(BASE/'summary.json',totals)
    (BASE/'report.html').write_text('\n'.join(chunks)+'</html>')
    print(totals)


if __name__=='__main__':
    render()
