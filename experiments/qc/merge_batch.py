"""Run the shared judge against an existing archive in a separate, resumable directory."""
import os,sys,hashlib
from pathlib import Path
from . import eight_run as run
from .merge_live import mode,version,digest
from .delivery import load
from .trio_lock import exclusive
from .batch_schedule import schedule
from kline.generation.kline_qc_coverage import resolve_plan
from kline.scoring.atomic import read,save

def identity(source,jobs):
    here=Path(__file__).resolve().parent
    files=[here/name for name in ('delivery.py','eight_run.py','supplemental.py','evidence_review.py','restored.py',
           'mandatory.py','capture.py','impact.py','rescue.py','rescue_code.py','full_agent.py','merge_batch.py','batch_schedule.py','trio_prefetch.py','browser_budget.py',
           'quality.py','state_review.py','goal_probe.py','risk_frames.py','row_probe.py','row_marker.py','row_review.py')]
    files.extend(here.parents[1]/n for n in (
            'kline/models.py',
            'kline/scoring/formal_reward.py',
            'kline/agent/agent_run.py',
            'kline/agent/agent_selfcheck.py',
            'kline/generation/rubric_atoms.py',
            'kline/scoring/finance_tool.py',
            'kline/scoring/reward_schemes.py',
            'kline/scoring/root_symptoms.py'))
    code=[hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
    spec={}
    for k,p in jobs.items():
        if not k.isalnum() or not p['q'].isalnum():raise ValueError('unsafe key')
        q=read(source/'rules'/(p['q']+'.json'))
        if q['query']!=p['query']:raise ValueError('query mismatch')
        resolve_plan(q['reward'])
        spec[k]=[q,p['fingerprint'],hashlib.sha256(Path(p['path']).read_bytes()).hexdigest()]
    from kline.scoring.reward_schemes import selected_policy
    extra=os.getenv('KLINE_EXTRA_QC','all')
    row=os.getenv('KLINE_ROW_QC','all' if extra=='all' else 'off')
    return digest([code,os.getenv("QC_COMBINE_ROOTS","0"),version(),mode(),selected_policy(),extra,row,os.getenv('QC_STRICT_EXTRA','0'),run.MODEL,run.api.reasoning_effort,os.getenv('QC_OUTPUT_LIMIT','32768'),spec])

def launch(source,keys):
    pages=read(source/'pages.json')
    jobs={}
    for k in keys or pages:
        p=pages[k].copy()
        p.pop('fingerprint',None)
        p['fingerprint']=load(p).digest
        jobs[k]=p
    dest=source/'batches'/identity(source,jobs)
    with exclusive(dest,'launch'):
        save(dest/'pages.json',jobs)
        save(dest/'inputs.json',{k:p['path'] for k,p in jobs.items()})
        for p in jobs.values():
            name=p['q']+'.json'
            save(dest/'rules'/name,read(source/'rules'/name))
        print(dest,flush=True)
        if any(not (dest/'reviewed/results'/(k+'.json')).exists() for k in jobs):
            schedule(dest,run.MODEL,run.api.reasoning_effort)
    return dest

if __name__=='__main__':launch(Path(sys.argv[1]).resolve(),sys.argv[2:])
