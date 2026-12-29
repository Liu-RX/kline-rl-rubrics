"""Run the shared judge against an existing archive in a separate, resumable directory."""
import os,sys,hashlib,shutil
from pathlib import Path
from . import eight_run as run
from .merge_live import mode,version,digest
from .delivery import load
from .supplemental import batch,review_all
from kline_qc_coverage import resolve_plan
from atomic import read,save

def identity(source,jobs):
    here=Path(__file__).resolve().parent
    files=[here/name for name in ('delivery.py','eight_run.py','supplemental.py','evidence_review.py','restored.py',
           'mandatory.py','capture.py','impact.py','rescue.py','rescue_code.py','full_agent.py','merge_batch.py',
           'quality.py','state_review.py','goal_probe.py','risk_frames.py','row_probe.py','row_marker.py','row_review.py')]
    files.extend(here.parents[1]/n for n in ('formal_reward.py','agent_run.py','agent_selfcheck.py','rubric_atoms.py','finance_tool.py','reward_schemes.py','root_symptoms.py'))
    code=[hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
    spec={}
    for k,p in jobs.items():
        if not k.isalnum() or not p['q'].isalnum():raise ValueError('unsafe key')
        q=read(source/'rules'/(p['q']+'.json'))
        if q['query']!=p['query']:raise ValueError('query mismatch')
        resolve_plan(q['reward'])
        spec[k]=[q,p['fingerprint'],hashlib.sha256(Path(p['path']).read_bytes()).hexdigest()]
    from reward_schemes import selected_policy
    extra=os.getenv('KLINE_EXTRA_QC','all')
    row=os.getenv('KLINE_ROW_QC','all' if extra=='all' else 'off')
    return digest([code,version(),mode(),selected_policy(),extra,row,os.getenv('QC_STRICT_EXTRA','0'),run.MODEL,os.getenv('QC_OUTPUT_LIMIT','32768'),spec])

def launch(source,keys):
    pages=read(source/'pages.json')
    jobs={}
    for k in keys or pages:
        p=pages[k].copy()
        p.pop('fingerprint',None)
        p['fingerprint']=load(p).digest
        jobs[k]=p
    dest=source/'batches'/identity(source,jobs)
    run.OUT=dest
    save(dest/'pages.json',jobs)
    save(dest/'inputs.json',{k:p['path'] for k,p in jobs.items()})
    for p in jobs.values():
        name=p['q']+'.json'
        save(dest/'rules'/name,read(source/'rules'/name))
    print(dest,flush=True)
    os.environ['QC_DEFER_REVIEW']='1'
    run.agents()
    run.stage('visual')
    run.stage('final')
    for arm in 'BC':batch(dest,arm)
    review_all(dest)
    return dest

if __name__=='__main__':launch(Path(sys.argv[1]).resolve(),sys.argv[2:])
