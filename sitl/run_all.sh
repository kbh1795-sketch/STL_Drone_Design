#!/bin/bash
# Re-fly every PX4 SITL case (SIH patch with tilt-dependent drag; mission clock starts after the take-off climb).
# Each run is skipped when its result file already exists, so the script can be restarted after an interruption.
cd "$(dirname "$0")"
export PX4_BUILD=${PX4_BUILD:-/home/claude/px4/PX4-Autopilot/build/px4_sitl_default}
python3 run_matrix.py B 30 10   # calibration experiment (20-min hover profile) -> sitl/results_calibration/
python3 run_matrix.py A 0 10    # deterministic matrix: recon pass/marginal x 6 winds, transport pass x 4, relay pass/marginal x 4
echo ALLDONE
