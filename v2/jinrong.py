"""Build a blind single-page pilot from the local 28182 inventory and a read-only SSH stream."""
import csv,hashlib,json,re,subprocess,tarfile
from pathlib import Path
from .gateway import ROOT
from .generate import save

BASE=ROOT/'evaluation/v2/jinrong'
REMOTE='/data/users/renxi/28182-history-11274-20261221'
DIMS='candle_text_overlap axis_text_overlap element_overlay edge_clipping interaction candle_render content_axis usability'.split()


def eligible(r):
    q=r['preview']
    return (r['source']=='finance_kline261112' and r['result'] in ('pass','fail')
            and all(s in q for s in ('交易日','前复权','K'))
            and re.search('悬停|鼠标|浮窗|移上|指上',q)
            and re.fullmatch(r'TR-[\w.-]+',r['id']))


def fetch(rows):
    paths={}
    for r in rows:
        home='samples/'+r['id']+'/'
        page,=json.loads(r['html_paths'])
        if not page.startswith(home+'artifacts/') or '..' in Path(page).parts:
            raise ValueError('invalid page')
        for name,src in [('query.txt',home+'query.txt'),('trajectory.jsonl',home+'trajectory.jsonl'),
                         ('manifest.json',home+'artifacts/manifest.json'),('page.html',page)]:
            paths[src]=BASE/'private'/r['id']/name
    stream(paths)


def stream(paths):
    cmd=['ssh','-T','-o','BatchMode=yes','jinrong','cd '+REMOTE+' && tar -czf - --null -T -']
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        proc.stdin.write(b''.join(s.encode()+b'\0' for s in paths))
        proc.stdin.close()
        with tarfile.open(fileobj=proc.stdout,mode='r|gz') as archive:
            for member in archive:
                if member.name not in paths or not member.isfile() or member.size>30000000:
                    raise ValueError('unexpected archive member')
                file=paths.pop(member.name)
                file.parent.mkdir(exist_ok=True,parents=True)
                file.write_bytes(archive.extractfile(member).read())
        if proc.wait() or paths:
            raise RuntimeError('incomplete sample download')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(r):
    home=BASE/'private'/r['id']
    q=(home/'query.txt').read_text().strip()
    page,=json.loads(r['html_paths'])
    meta,=[e for e in json.loads((home/'manifest.json').read_text()) if e['exported_path']==page]
    body=(home/'page.html').read_bytes()
    if sha(body)!=meta['sha256'] or sha(q.encode())!=r['query_hash']:
        raise ValueError('hash mismatch')
    events=[json.loads(s) for s in (home/'trajectory.jsonl').read_text().splitlines()]
    answers=[e['payload'].get('content','') for e in events if e['type']=='final_answer']
    if not answers or Path(page).name not in answers[-1]:
        return None
    # Never pass raw trace, API outputs, historical QC, user identity or answer text to the model.
    trace=[dict(seq=e['seq'],type=e['type'],bytes=len(str(e['payload'].get('content','')).encode()))
           for e in events if e['type'] in ('tool_call','tool_result','file_generated','final_answer')]
    key='q'+r['query_hash'][:12]
    save(BASE/'blind'/key/'trace.json',dict(events=trace,final_filename_matches=True,sha256=sha(body)))
    (BASE/'blind'/key/'page.html').write_bytes(body)
    return dict(id=key,query=q)


def main():
    BASE.mkdir(exist_ok=True,parents=True,mode=0o700)
    with (ROOT.parent/'K线单页候选.csv').open(encoding='utf-8-sig') as f:
        pool=sorted(filter(eligible,csv.DictReader(f)),key=lambda r:r['query_hash'])
    selected=[]
    for outcome in ['pass','fail']:
        selected.extend([r for r in pool if r['result']==outcome][:10])
    fetch(selected)
    groups={'dev':[],'holdout':[]}
    labels={}
    seen=set()
    for r in selected:
        if r['query_hash'] in seen:
            continue
        seen.add(r['query_hash'])
        n=sum(x['result']==r['result'] for x in labels.values())
        if n>=6:
            continue
        obj=prepare(r)
        if not obj:
            continue
        groups['dev' if n<3 else 'holdout'].append(obj)
        labels[obj['id']]={k:r[k] for k in ['id','result',*DIMS]}
    for split,qs in groups.items():
        save(BASE/(split+'.json'),sorted(qs,key=lambda x:x['id']))
        print(split,len(qs))
    save(BASE/'queries.json',sorted(groups['dev'],key=lambda x:x['id'])+sorted(groups['holdout'],key=lambda x:x['id']))
    save(BASE/'private/labels.json',labels)


if __name__=='__main__':
    main()
