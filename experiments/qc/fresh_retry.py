"""Retain the incomplete ledger then replay only browser probe failures."""
from .fresh_run import D,run,read
from . import fresh_audit as fa
from .merge_run import save
from .delivery import contextual
from .general import retry
from kline.scoring.formal_reward import supplement
import os
os.environ.update(QC_DEFER_REVIEW='1',KLINE_V28='ABC')
for f in (D/'reviewed/results').glob('*.json'):
    if not read(f)['impact'].get('error'):continue
    k=f.stem
    if not all((D/t/f.name).exists() for t in ['audit','matches']):continue
    for t in ['final/results','reviewed/results','matches','audit','seal']:
        prev=D/t/f.name
        save(D/'incomplete'/t/f.name,read(prev))
    (D/'final/results'/f.name).unlink()
    run.OUT=D
    run.stage('final',[k])
    b=read(D/'final/results'/f.name)
    assert not b['impact'].get('error')
    p=fa.PAGES[k]
    run.OUT=D/'recovery';run.configure()
    run.api.worker.key,run.api.worker.seq=k,0
    result=retry(lambda:supplement(b,p['path'],p['query'],D/'supplemental',k,contextual(run.api.ask,p)))
    save(f,result)
    for mode in ['matches','audit']:
        fa.mode=mode
        run.OUT=fa.audit.OUT=D/mode
        run.configure()
        (D/mode/f.name).unlink()
        fa.work(k)
