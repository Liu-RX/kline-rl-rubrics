"""Rollcraft judge + objective post-review for one independent final workspace."""
import argparse,hashlib,shutil,subprocess,uuid
from pathlib import Path
from . import experiment as exp
from .experiment import MODEL,HOST,IMAGE,load,write,prepare,run,ROOT

def preview(case):
    spec=load(case/'spec.json')
    spec['prompt']=spec['prompt'].replace('用 /app/submission 下的绝对路径','只用 /app/preview 下的绝对路径，此目录为同一交付的浏览器专用副本')
    spec['prompt']+='\n浏览器务必打开 /app/preview 副本。合并测试，及时交卷。按 visual 布尔值选择计分档，false 只能给 0 或 1。'
    spec['inputs'].append('preview')
    write(case/'spec.json',spec)
    shutil.copytree(case/'submission',case/'preview')

def send(host,root,case):
    subprocess.run(['ssh',host,'mkdir -p ~/lrx/finance/'+root+'/B'],check=True)
    subprocess.run(['rsync','-az',str(case),host+':lrx/finance/'+root+'/B/'],check=True)
    subprocess.run(['rsync','-az',str(ROOT/'rollout/collect.py'),str(ROOT/'rollout/check.py'),
                    host+':lrx/finance/rollout/'],check=True)

def fetch(host,root,dest):
    subprocess.run(['ssh',host,'cd ~/lrx/finance && host/bin/python -m rollout.collect '+root],check=True)
    subprocess.run(['rsync','-az',host+':lrx/finance/'+root+'/verified/',str(dest/'verified')+'/'],check=True)

def validate(case):
    for name,digest in load(case/'hashes.json').items():
        if hashlib.sha256((case/'submission'/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('input changed '+name)

def evaluate(args):
    # Execute in a fresh interpreter so each invocation owns its evidence paths.
    out=args.output.resolve()
    exp.OUT=out
    exp.DATA=out/'inputs'
    from . import challenge,referee,boundary,interaction_replay,surface,paint,action_review,recover
    from .metrics import read
    from playwright.sync_api import sync_playwright
    key='kline__r01'
    case=out/'B'/key
    if not args.resume:
        out.mkdir(exist_ok=False,parents=True)
        work=exp.DATA/'tasks'/key/'workspace'
        work.parent.mkdir(parents=True)
        work.symlink_to(args.workspace.resolve(),target_is_directory=True)
        prepare(work,args.query.read_text().strip(),load(args.rules),case,MODEL,IMAGE)
        preview(case)
        root='evaluation-'+uuid.uuid4().hex
        send(args.host,root,case)
        write(out/'job.json',dict(root=root,host=args.host))
    job=load(out/'job.json')
    root=job['root']
    if not __import__('re').fullmatch('evaluation-[a-f0-9]{32}',root) or job['host']!=args.host:
        raise ValueError('wrong job')
    validate(case)
    for attempt in range(3):
        if read('B',key):break
        try:run(args.host,root+'/B/'+key,MODEL,True)
        except subprocess.CalledProcessError as exc:
            if exc.returncode==255:raise
        fetch(args.host,root,out)
    primary=read('B',key)
    if not primary:raise ValueError('No valid primary result. See verified audit files.')
    challenge.capture()
    challenge.review(case)
    referee.referee(case,strict=True)
    surface.extract(case)
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        interaction_replay.probe(b,case)
        boundary.probe(b,case)
        b.close()
    paint.inspect(case)
    # Expensive all-frame visual suggestions are diagnostic only, never additional scores.
    if args.visual_audit:action_review.check(case)
    validate(case)
    final=recover.stages(case)[-1]
    write(out/'result.json',dict(final,paths=primary['paths'],audit=primary['audit'],attempts=primary['attempts']))
    print(out/'result.json',final['score'])

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for field in ('workspace','query','rules','output'):ap.add_argument('--'+field,type=Path,required=True)
    ap.add_argument('--host',default=HOST)
    ap.add_argument('--resume',action='store_true')
    ap.add_argument('--visual-audit',action='store_true')
    evaluate(ap.parse_args())
