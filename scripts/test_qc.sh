#!/bin/sh
# Run from any working directory with a Python environment containing Chromium support.
set -eu
cd "$(dirname "$0")/.."
exec "${PYTHON:-python3}" -m unittest \
  tests.test_cli tests.test_atomic_formal tests.test_rubric_atoms tests.test_formal_reward \
  experiments.qc.test_geometry experiments.qc.test_visual_pass \
  experiments.qc.test_mandatory experiments.qc.test_impact \
  experiments.qc.test_impact_controls experiments.qc.test_impact_consistency \
  experiments.qc.test_rescue experiments.qc.test_supplemental \
  experiments.qc.test_merge experiments.qc.test_general \
  tests.test_reward_schemes tests.test_root_symptoms experiments.qc.test_quality \
  experiments.qc.test_state_review experiments.qc.test_row_review \
  experiments.qc.test_batch_schedule experiments.qc.test_trio_schedule experiments.qc.test_trio_speed
