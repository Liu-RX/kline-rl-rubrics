"""Render counts from a completed experiment; leave annotations in report.md intact."""
from kline.legacy.trio_report import BASE,read

def render(s):
    sections=[]
    for scope in ['全部条目','客观','视觉','按产物']:
        ms=s['metrics'][scope]
        best=max(ms[:3],key=lambda m:m['tp'])
        u=ms[3]
        sections.append(f"## {scope}\n\n共 {u['total']} 个判断，参照标记 {u['tp']+u['fn']} 个。并集相较命中最多的单模型 {best['name']} 多命中 {u['tp']-best['tp']} 个，多报 {u['fp']-best['fp']} 个。\n")
        sections.append('| 策略 | 命中 | 漏筛 | 误报 | 漏筛率 | 精确率 | 准确率 | F1 |\n|---|---:|---:|---:|---:|---:|---:|---:|')
        for m in ms:
            if scope!='全部条目' and m['name'] not in s['policies'][:5]:continue
            sections.append('| {name} | {tp} | {fn} | {fp} | {miss:.2%} | {precision:.2%} | {accuracy:.2%} | {f1:.3f} |'.format(**m))
        sections.append('')
    return '\n'.join(sections)

if __name__=='__main__':
    p=BASE/'report.md'
    marker='<!-- metrics -->'
    p.write_text(p.read_text('utf8').split(marker)[0]+marker+'\n\n'+render(read(BASE/'summary.json')),'utf8')
