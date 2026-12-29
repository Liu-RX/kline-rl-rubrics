"""Build a local reviewer workspace from the archived Trio matching run."""
import csv, hashlib, html, json, re, shutil, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'evaluation/v2/qc/crossover/trio200'
OUT = ROOT / 'missed'
CATEGORIES = dict(interaction_note='交互', usability_note='可用性', content_axis_note='内容与坐标轴',
                  candle_text_overlap_note='蜡烛与文字', axis_text_overlap_note='坐标轴与文字',
                  element_overlay_note='元素遮挡', edge_clipping_note='边缘裁切', candle_render_note='蜡烛绘制')
FRAMES = {'base-full':'初始', 'hover0-full':'悬停 1', 'hover1-full':'悬停 2', 'hover2-full':'悬停 3',
          'volume0':'成交量', 'zoom':'放大', 'deep':'深度放大', 'pan0':'右移', 'pan1':'左移',
          'drag28':'拖动', 'early':'向右拖后', 'late':'向左拖后', 'limit15':'左侧缩放', 'limit85':'右侧缩放'}

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def reports(arm):
    """Index the published scores and actual charges, excluding post-hoc audit opinions."""
    def rows(kind):
        with (ROOT/f'{arm}_{kind}.csv').open(encoding='utf-8-sig', newline='') as f:
            yield from csv.DictReader(f)
    index = {r['key']: (int(r['score']), {}) for r in rows('scores')}
    for r in rows('charges'):
        index[r['key']][1][r['id']] = r
    return index

def assessment(arm, key, matches, report):
    score, charges = report
    # The human-match report was sealed against reviewed/results, after additional probes.
    result = read(ROOT/arm/'B/reviewed/results'/f'{key}.json')
    paid = result['fixedPenalties']
    assert result['rewardPolicy'] == 'B' and abs(result['score']*100-score) < 1e-6
    assert paid.keys() == charges.keys()
    assert all(m['hit'] in paid for m in matches if m['hit'])
    gate = result['gateFailed']
    assert score == (0 if gate else max(0, 100-sum(paid.values())))
    ledger = result['ledger']
    roots = {r['group']: r['id'] for r in ledger if r['id'] in paid}
    items, other = [], []
    for row in ledger:
        uid = row['id']
        entry = dict(id=uid, item=row['item'], why=row['why'])
        if uid in paid:
            charge = charges[uid]
            level = charge['level']
            assert charge['why'] == row['why'] and paid[uid] == {'S0':20,'S1':10,'S2':1}[level]
            items.append(dict(entry, level=level, points=paid[uid],
                              gate=bool(gate and row.get('gate')),
                              matched=[m['issue'] for m in matches if m['hit']==uid]))
        else:
            other.append(dict(entry, linked=roots.get(row.get('group'))))
    assert len(items) == len(paid)
    items.sort(key=lambda r: -r['points'])
    return dict(score=score, gate=gate, items=items, other=other)

# Keep the sandbox opaque. Some products read theme preferences at startup.
PREVIEW_STORAGE = """<script>
try { void window.localStorage } catch {
 const data = new Map();
 Object.defineProperty(window, 'localStorage', {value: {
   getItem(k){return data.get(String(k)) ?? null},
   setItem(k,v){data.set(String(k),String(v))},
   removeItem(k){data.delete(String(k))},clear(){data.clear()},
   key(n){return [...data.keys()][n] ?? null},get length(){return data.size}
 }});
}
</script>"""

def assets(arm,key,path,page):
    directory=OUT/'assets'/key
    directory.mkdir(exist_ok=True,parents=True)
    def copy(src,name):
        dest=directory/name
        shutil.copyfile(src,dest)
        return dest.relative_to(OUT).as_posix()
    src=copy(path,'product.html')
    preview=src
    if 'localStorage' in page:
        text,n=re.subn(r'(<head\b[^>]*>)',lambda m:m[0]+PREVIEW_STORAGE,page,count=1,flags=re.I)
        assert n
        file=directory/'preview.html'
        file.write_text(text)
        preview=file.relative_to(OUT).as_posix()
    s=ROOT/arm/'B/supplemental'
    shots=[]
    for name,title in FRAMES.items():
        f=s/'B'/key/(name+'.jpg')
        if not f.is_file():
            f=next((s/'state'/key).glob('*/**/'+name+'.jpg'),None)
        if f:
            shots.append([title,copy(f,name+'.jpg')])
    assert shots and shots[0][0]=='初始'
    return src,preview,shots

def build():
    cases=[]
    flat=[]
    published = {a: reports(a) for a in ['base','blind']}
    for source in ['truth','extra_notes']:
        extra=source=='extra_notes'
        with (ROOT/(source+'.csv')).open(encoding='utf-8-sig') as f:
            lookup={(r['arm'],r['key'],int(r['index'])):r for r in csv.DictReader(f) if not r['match'].strip()}
        for arm in ['base','blind']:
            d=ROOT/arm
            gold=read(d/'gold.json')
            for key,p in read(d/'pages.json').items():
                matches=read(d/'checks/matches/result'/(key+'.json'))
                if extra:
                    if matches or gold[key]['kind']!='fail':continue
                    matches=[dict(issue=v,hit='',level='') for v in gold[key]['notes'].values()]
                selected=[]
                for index,m in enumerate(matches,1):
                    if m['hit']:continue
                    row=lookup.pop((arm,key,index))
                    assert row['issue']==m['issue']
                    selected.append(dict(id=f'{arm}-{key}-{index}',text=m['issue'],level=m['level'],
                                         status=row['status'],flash=row['flashWhy'],neon=row['neonWhy']))
                if not selected:continue
                path=Path(p['path'])
                doc=read(Path(p['delivery']))
                rel=path.relative_to(Path(p['delivery']).parent/'files').as_posix()
                assert hashlib.sha256(path.read_bytes()).hexdigest()==doc['files'][rel]
                page=path.read_text(errors='replace')
                title=re.search(r'<title\b[^>]*>(.*?)</title>',page.split('<body')[0],re.I|re.S)
                title=' '.join(html.unescape(title[1]).split()) if title else path.stem
                src,preview,shots=assets(arm,key,path,page)
                notes=[[CATEGORIES.get(k,k),v] for k,v in gold[key]['notes'].items()]
                c=dict(key=key,arm=arm,title=title,query=p['query'],answer=doc['answer'],src=src,preview=preview,shots=shots,
                       notes=notes,issues=selected,extra=extra,
                       evaluation=assessment(arm,key,matches,published[arm][key]),
                       also=[m for m in matches if m['hit']])
                cases.append(c)
                if not extra:
                    for i in selected:
                        flat.append([arm,key,title,i['id'],i['text'],' | '.join(x[1] for x in notes),src,p['query']])
        assert not lookup
    assert len(set(c['key'] for c in cases))==len(cases)
    primary=[c for c in cases if not c['extra']]
    assert len(primary)==91 and len(flat)==126 and len(cases)==96
    assert sum(i['status']=='双审支持缺陷' for c in primary for i in c['issues'])==8
    with (OUT/'misses.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['批次','产物编号','标题','问题编号','未命中拆项','该页人工原话（含其他意见）','交付网页','用户问题'])
        w.writerows(flat)
    with (OUT/'pipeline.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['批次','产物编号','标题','正式得分','门槛归零','编号','等级','B 方案名义扣分',
                    '评测意见','匹配的人工意见','检查要求'])
        for c in cases:
            ev=c['evaluation']
            prefix=[c['arm'],c['key'],c['title'],ev['score'],'是' if ev['gate'] else '否']
            for r in ev['items']:
                w.writerow(prefix+[r['id'],r['level'],r['points'],r['why'],' | '.join(r['matched']),r['item']])
            if not ev['items']:
                w.writerow(prefix+['','',0,'无正式扣分','',''])
    data=json.dumps(cases,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    template=(Path(__file__).with_name('trio_misses_view')/'index.html').read_text()
    (OUT/'index.html').write_text(template.replace('/*ARCHIVE*/',data))
    for name,fragment in [('focus','focus'),('blind','all//blind')]:
        url='index.html#'+fragment
        (OUT/(name+'.html')).write_text(
            f'<meta charset="utf-8"><meta http-equiv="refresh" content="0;url={url}">'
            f'<a href="{url}">打开筛选后的看板</a>')
    with zipfile.ZipFile(ROOT/'missed.zip','w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(ROOT))
    print(len(primary),len(flat),sum(len(c['shots']) for c in cases))
if __name__=='__main__':build()
