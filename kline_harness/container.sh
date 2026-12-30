#!/usr/bin/env bash
# Reuse the existing deployment image and browser, with an offline data plane.
set -euo pipefail
mode=$1
shift
here=$(cd -- "$(dirname -- "$0")" && pwd)
deployment=$(dirname "$here")
ledger=/data1/l00947525/ppt_qc_ledger/runtime/gen_native_deadline_1116
harness=$(dirname "$deployment")
run=$(realpath "${KLINE_EVAL_RUN:?}")
packages="${KLINE_EVAL_PACKAGES:-$harness/browser/python-packages}"
if [[ ! -d "$packages/playwright" ]]; then packages="$run/packages"; fi
test -d "$packages/playwright"
mounts=()
run_as="$(id -u l00947525):$(id -g l00947525)"
case "$mode" in
  collect)
    data="$run/dataset"
    output="$run/evidence"
    network=none
    mkdir -p "$output"
    args=(python -m kline.scoring.collect_kline_evidence /dataset /output "$@")
    ;;
  score)
    data="$run/dataset"
    output="$run/stage1"
    network=bridge
    mkdir -p "$output"
    config=$(realpath "${KLINE_EVAL_MODEL_CONFIG:-$run/model.conf}")
    scoped_config=$(mktemp "$run/.score-config-XXXXXX")
    trap 'rm -f -- "$scoped_config"' EXIT
    install -m 400 -o "${run_as%%:*}" -g "${run_as##*:}" "$config" "$scoped_config"
    mounts=(-v "$run/rubrics:/rubrics:ro" -v "$run/evidence:/evidence:ro" -v "$scoped_config:/model.conf:ro")
    args=(python -m kline.legacy.judge_kline_rollouts /rubrics/rubrics.json /rubrics/reward_map.json /dataset /evidence /output --config /model.conf "$@")
    ;;
  browser)
    data=$(realpath "$1")
    output=$(realpath "$2")
    network=none
    args=(timeout --kill-after=5s 540s python /eval/browser_session.py /dataset "$3" /output)
    ;;
  *) exit 2 ;;
esac
chown "$run_as" "$output"
chmod 700 "$output"
docker run --rm -i --user "$run_as" --cap-drop ALL \
  --security-opt no-new-privileges --read-only --network "$network" \
  --cpus 2 --memory 3g --pids-limit 384 --shm-size 512m \
  --tmpfs /tmp:rw,exec,nosuid,nodev,size=768m -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -e PYTHONPATH=/packages:/eval -e KLINE_CHROMIUM_EXECUTABLE=/deployment/bin/chromium \
  -e KLINE_MODEL_STREAM=1 -e FC_LANG=zh-cn \
  -v "$deployment/kline:/eval/kline:ro" -v "$here:/eval:ro" -v "$deployment/bin:/deployment/bin:ro" \
  -v "$packages:/packages:ro" -v "$data:/dataset:ro" -v "$output:/output:rw" \
  -v "$ledger/sysroot/usr/share/fonts:/usr/local/share/fonts/harness:ro" -v "$ledger/browsers:/browsers:ro" -v "$ledger/sysroot/usr/lib/aarch64-linux-gnu:/render-libs:ro" \
  "${mounts[@]}" finance-harness:032c6c3 "${args[@]}"

