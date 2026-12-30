"""Offline dashboard for the sealed Trio blind cohort; no new model calls."""
import csv, json, html, hashlib, re
from pathlib import Path
from . import trio_misses as review

ROOT = review.ROOT
OUT = ROOT/'blind_board'


def build():
    review.OUT = OUT
    source = ROOT/'blind'
    gold = review.read(source/'gold.json')
    reports = review.reports('blind')
    audits = {}
    for name in ('truth','extra_notes'):
        with (ROOT/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                if r['arm']=='blind':
                    audits[r['key'],int(r['index'])] = r
    cases = []
    for key,p in review.read(source/'pages.json').items():
        g = gold[key]
        matches = review.read(source/'checks/matches/result'/(key+'.json'))
        issues = []
        for i,m in enumerate(matches,1):
            a = audits.pop((key,i))
            assert (m['issue'],m['hit']) == (a['issue'],a['match'])
            issues.append(dict(text=m['issue'],level=m['level'],hit=m['hit'],status=a['status'],
                               flash=a['flashWhy'],neon=a['neonWhy']))
        notes = []
        for i,(category,text) in enumerate(g['notes'].items(),1):
            extra = '' if matches else audits.pop((key,i))['status']
            notes.append([review.CATEGORIES.get(category,category),text,extra])
        ev = review.assessment('blind',key,matches,reports[key])
        for item in ev['items']:
            audit = reports[key][1][item['id']]
            item.update(status=audit['status'],note=audit['note'])
        doc = review.read(Path(p['delivery']))
        path = Path(p['path'])
        rel = path.relative_to(Path(p['delivery']).parent/'files').as_posix()
        assert hashlib.sha256(path.read_bytes()).hexdigest()==doc['files'][rel]
        page = path.read_text(errors='replace')
        t = re.search(r'<title\b[^>]*>(.*?)</title>',page,re.I|re.S)
        title = ' '.join(html.unescape(t[1]).split()) if t else path.stem
        src,preview,shots = review.assets('blind',key,path,page)
        cases.append(dict(key=key,uid=g['id'],kind=g['kind'],title=title,query=p['query'],
                          answer=doc['answer'],src=src,preview=preview,shots=shots,
                          notes=notes,issues=issues,**ev))
    assert not audits and len(cases)==len(reports)==100
    data = json.dumps(cases,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    (OUT/'index.html').write_text(Path(__file__).with_suffix('.html.in').read_text().replace('/*DATA*/',data))
    print(len(cases),sum(len(c['shots']) for c in cases),sum(c['score'] for c in cases)/100,
          sum(len(c['issues']) for c in cases),sum(len(c['items']) for c in cases))


if __name__=='__main__':
    build()
