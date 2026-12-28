#!/bin/bash
# Run from repo root after fresh_draw. Each stage resumes from completed pages.
export QC_REQUEST_TIMEOUT=120 QC_OUTPUT_LIMIT=20000 QC_DEFER_REVIEW=1 QC_AGENT_WORKERS=30 QC_STAGE_WORKERS=18 QC_BROWSER_SLOTS=4 QC_EXTRA_WORKERS=12 KLINE_V28=ABC
D=evaluation/v2/qc/crossover/quality100
function stage(){
for i in 1 2 3;do .venv/bin/python -u -m experiments.qc.fresh_run "$1" >>"$D/$1.log" 2>&1 && break;done
}
touch $D/{generating,judging,inspecting,reviewing}
(stage generate;rm -f $D/generating)&
(stage agent;rm -f $D/judging)&
(stage visual;rm -f $D/inspecting)&
(stage final;rm -f $D/reviewing)&
(stage B;stage C)&
stage review &
wait
.venv/bin/python - <<'PY'
from experiments.qc.fresh_run import D,read
assert set(read(D/'pages.json'))=={f.stem for f in (D/'reviewed/results').glob('*.json')}
PY
