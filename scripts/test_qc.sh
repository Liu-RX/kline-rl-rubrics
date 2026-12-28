#!/bin/sh
# Run from any working directory with a Python environment containing Chromium support.
set -eu
cd "$(dirname "$0")/.."
exec "${PYTHON:-python3}" -m unittest \
  test_atomic_formal test_rubric_atoms test_formal_reward \
  experiments.qc.test_geometry experiments.qc.test_visual_pass \
  experiments.qc.test_mandatory experiments.qc.test_impact \
  experiments.qc.test_impact_controls experiments.qc.test_impact_consistency \
  experiments.qc.test_rescue experiments.qc.test_supplemental \
  experiments.qc.test_merge experiments.qc.test_general
