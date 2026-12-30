#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
export KLINE_EVAL_RUN
KLINE_EVAL_RUN=$(realpath -- "${1:?Usage: run_evaluation.sh RUN_DIR MODEL_CONFIG [all|collect|score|follow-up]}")
export KLINE_EVAL_MODEL_CONFIG
KLINE_EVAL_MODEL_CONFIG=$(realpath -- "${2:?model config is required}")
export PYTHONPATH="$(dirname "$here")${PYTHONPATH:+:$PYTHONPATH}"
phase=${3:-all}
if [[ "$phase" == all || "$phase" == collect ]]; then
    bash "$here/container.sh" collect --jobs "${KLINE_EVAL_BROWSER_JOBS:-2}"
fi
if [[ "$phase" == all || "$phase" == score ]]; then
    bash "$here/container.sh" score --jobs "${KLINE_EVAL_SCORE_JOBS:-6}" --group-size 1 \
        --attempts 2 --timeout 105 --vision-model "${KLINE_EVAL_VISION_MODEL:-gemini-3.8-flash}" \
        --vision-attempts 1 --vision-fallback-model deepseek-v4.1-flash-1017
fi
if [[ "$phase" == all || "$phase" == follow-up ]]; then
    PYTHONDONTWRITEBYTECODE=1 python3 "$here/follow_up.py" "$KLINE_EVAL_RUN" \
        "$KLINE_EVAL_RUN/stage1" "$KLINE_EVAL_RUN/stage2" --config "$KLINE_EVAL_MODEL_CONFIG" \
        --planner "${KLINE_EVAL_AGENT_MODEL:-gemini-3.8-flash}" \
        --verifier "${KLINE_EVAL_REVIEW_MODEL:-gemini-3.8-flash}" --jobs "${KLINE_EVAL_AGENT_JOBS:-3}"
fi
case "$phase" in
    all|collect|score|follow-up) ;;
    *) exit 2 ;;
esac

