#!/bin/bash
# Run only from the repository root, after next100_prepare.
set -eu
umask 077
D=evaluation/v2/qc/crossover/next100
export QC_BROWSER_SLOTS=1 QC_STAGE_WORKERS=23 QC_EXTRA_WORKERS=14
stage() {
    local arm=$1 mode=$2 attempt
    for attempt in 1 2 3; do
        .venv/bin/python -u -m experiments.qc.next100 "$arm" "$mode" >>"$D/$arm-$mode.log" 2>&1 && return 0
    done
    echo "Incomplete $arm $mode"
    return 1
}
run_arm() {
    local arm=$1
    if [ "$arm" = B ];then export QC_AGENT_WORKERS=19 QC_STAGE_WORKERS=38 QC_EXTRA_WORKERS=36
    else export QC_AGENT_WORKERS=9;fi
    (stage "$arm" agent || echo "agent retry needed"; rm -f "$D/$arm/judging") &
    (stage "$arm" visual || echo "visual retry needed"; rm -f "$D/$arm/inspecting") &
    stage "$arm" pack &
    (stage "$arm" final || echo "final retry needed"; rm -f "$D/$arm/reviewing") &
    (stage "$arm" B || echo "B retry needed"; stage "$arm" C) &
    stage "$arm" review &
    wait
    stage "$arm" check
}
for arm in A B;do touch "$D/$arm"/{generating,judging,inspecting,reviewing};done
(stage shared generate || echo "generation retry needed";rm -f "$D"/{A,B}/generating) &
run_arm B & b=$!
run_arm A & a=$!
status=0
wait "$b" || status=1
wait "$a" || status=1
exit "$status"
