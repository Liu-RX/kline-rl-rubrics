#!/bin/bash
# Run only from the repository root, after trio_draw and trio_split.
set -eu
umask 077
# Use both only after the blind configuration has been frozen. No cross-batch barrier.
if [ "${1:-}" = both ]; then
    bash "$0" base & base_pid=$!
    bash "$0" blind & blind_pid=$!
    status=0
    wait "$base_pid" || status=1
    wait "$blind_pid" || status=1
    exit "$status"
fi
D=evaluation/v2/qc/crossover/trio200/${1:?base, blind or both}
export QC_STAGE_WORKERS=${QC_STAGE_WORKERS:-48} QC_EXTRA_WORKERS=${QC_EXTRA_WORKERS:-44}
export QC_AGENT_WORKERS=${QC_AGENT_WORKERS:-28} QC_REVIEW_WORKERS=${QC_REVIEW_WORKERS:-40}
stage() {
    local arm=$1 mode=$2 attempt
    for attempt in 1 2 3; do
        .venv/bin/python -u -m experiments.qc.trio_run "${D##*/}" "$arm" "$mode" >>"$D/$arm-$mode.log" 2>&1 && return 0
    done
    echo "Incomplete $arm $mode"
    return 1
}
run_arm() {
    local arm=$1 final_pid extra_pid review_pid code_pid
    stage "$arm" impact &
    (stage "$arm" agent || echo "agent retry needed"; rm -f "$D/$arm/judging") &
    (stage "$arm" visual || echo "visual retry needed"; rm -f "$D/$arm/inspecting") &
    stage "$arm" pack &
    stage "$arm" final &
    final_pid=$!
    stage "$arm" B &
    extra_pid=$!
    stage "$arm" C &
    code_pid=$!
    stage "$arm" review &
    review_pid=$!
    # Review consumes both producers as they finish each page.
    wait "$final_pid" || echo "final retry needed"
    wait "$code_pid" || echo "C retry needed"
    wait "$extra_pid" || echo "supplemental retry needed"
    rm -f "$D/$arm/reviewing"
    wait "$review_pid" || echo "review retry needed"
    rm -f "$D/$arm/auditing"
    wait
    stage "$arm" check
}
test "$1" = base || test "$1" = blind
export QC_TRIO_LAUNCH="$(date +%s)-$$"
touch "$D/B"/{generating,judging,inspecting,reviewing,auditing}
(stage shared generate || echo "generation retry needed";rm -f "$D/B/generating") &
run_arm B
