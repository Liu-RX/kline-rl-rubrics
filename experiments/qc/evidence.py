"""Attach reproducible browser facts to visual candidates without reading labels."""
from .sample import D, read, save
from kline_qc_evidence import axis_collisions


def axis_review(frames, sweep):
    for shot, charts in frames.items():
        if shot not in ('initial','rest','panRest') and not shot.startswith('wheel'):
            continue
        if not sweep and shot not in ('initial','rest'):
            continue
        for item in axis_collisions(charts):
            a,b = item['labels']
            yield dict(id='A', shot=shot, risk=True, evidence=item,
                       why=f'轴区文字 {a[0]} 与 {b[0]} 绘制边界相交 {item["overlap_px"]} 像素，复核是否压字或遮住刻度。')


def evaluate(base, key, stage):
    folder=base/'instrumented'/key
    frames=read(folder/'frames.json')
    visual=read(base/'v2/gemini-3.8-flash'/(key+'.json'))
    # Retain the first reproducer per class. Repeated frames are not extra penalties.
    candidates=list(axis_review(frames, stage!='rest'))[:1]
    out=dict(visual=visual['findings'], browser=candidates,
             instrumented=any(c['texts'] for rows in frames.values() for c in rows))
    save(base/'review'/stage/(key+'.json'),out)
    return out


if __name__=='__main__':
    for base in (D,D/'replay'):
        for stage in ('rest','sweep'):
            results={k:evaluate(base,k,stage) for k in read(base/'inputs.json')
                     if base!=D or int(k[1:])>=2}
            print(base.name,stage,len(results),[(k,c['shot']) for k,v in results.items()
                  for c in v['browser']], 'no text',[k for k,v in results.items() if not v['instrumented']])
