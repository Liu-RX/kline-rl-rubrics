"""Attach reproducible browser facts to visual candidates without reading labels."""
from .sample import D, read, save
from kline.scoring.kline_qc_evidence import axis_collisions, dynamic_dates, repeated_date, clipped_dates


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
    if stage in ('hover','clip','slider'):
        dates=read(folder/'dates.json')
        def at(name):
            return dynamic_dates(frames[name], dates[name])
        for left,right in [('priceL','priceR'),('volL','volR')]:
            if not all(k in frames for k in ('rest',left,right)):continue
            fact=repeated_date(at('rest'),at(left),at(right))
            if fact:
                candidates.append(dict(id='I',shot=left,compare=right,risk=True,evidence=fact,
                    why='左右两次悬停均出现至少三处同日动态读数。需核对遮挡或题面要求，重复本身不自动扣分。'))
                break
    if stage in ('clip','slider'):
        checks={s:v for s,v in frames.items() if s.startswith('wheel') or s in ('rest','initial','panRest')}
        if stage=='slider':
            checks.update(read(folder/'slider.json')['frames'])
        clips=[(s,t) for s,v in checks.items() for t in clipped_dates(v)]
        emitted=set()
        for shot,t in sorted(clips,key=lambda x:-x[1]['pixels']):
            location=('left' if t['box'][0]<t['chart'][0] else 'right',
                      'handle' if shot.endswith('Edge') and t['box'][1]>t['chart'][3]-50 else 'axis')
            if location in emitted:continue
            emitted.add(location)
            candidates.append(dict(id='E',shot=shot,risk=True,evidence=t,
                why=f"日期 {t['text']} 超出图框 {t['pixels']} 像素，查看原图确认裁切。"))
    out=dict(visual=visual['findings'], browser=candidates,
             instrumented=any(c['texts'] for rows in frames.values() for c in rows))
    save(base/'review'/stage/(key+'.json'),out)
    return out


if __name__=='__main__':
    for base in (D,D/'replay'):
        for stage in ('rest','sweep','hover','clip','slider'):
            results={k:evaluate(base,k,stage) for k in read(base/'inputs.json')
                     if base!=D or int(k[1:])>=2}
            print(base.name,stage,len(results),[(k,c['shot']) for k,v in results.items()
                  for c in v['browser']], 'no text',[k for k,v in results.items() if not v['instrumented']])
