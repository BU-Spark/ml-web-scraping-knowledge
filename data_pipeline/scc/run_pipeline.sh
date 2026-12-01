#!/bin/bash -l
# SCC batch job: run the whole pipeline (scrape -> chunk -> extract -> validate -> dedupe -> embed)
# with outputs in team project space. Upload is never part of this job; run it separately with
# `python3 -m data_pipeline.run_pipeline --from upload --upload --run-dir <run folder>`.
#
# Submit from the repository root (a clone with .venv and a .env holding ANTHROPIC_API_KEY and
# SCRAPER_CONTACT):
#   qsub -P sparkgrp data_pipeline/scc/run_pipeline.sh
#   qsub -P sparkgrp -v FROM=chunk,RUN_DIR=/projectnb/.../runs/2026-12-01 data_pipeline/scc/run_pipeline.sh
# Optional -v settings: DATA (project-space data folder), RUN_DIR, FROM, TO, CATS,
# INTERNAL_DIR, ONLY_NEW=1 (extract only documents not yet in DATABASE_URL), PYTHON_MODULE.
# If the job hits its time limit, resubmit with FROM=<stage that was running> and the same RUN_DIR.

#$ -N pipeline
#$ -cwd
#$ -l h_rt=24:00:00
#$ -j y

set -euo pipefail

if [ -n "${PYTHON_MODULE:-}" ]; then
  module load "$PYTHON_MODULE"
fi

REPO="${REPO:-${SGE_O_WORKDIR:-$PWD}}"
cd "$REPO"
if [ ! -x .venv/bin/python ]; then
  echo "Missing .venv/bin/python. Create the SCC environment and install requirements.txt first." >&2
  exit 1
fi

DATA="${DATA:-/projectnb/sparkgrp/ml-salesforce-webscraping-mcp/DATA/output}"
RUN_DIR="${RUN_DIR:-$DATA/runs/$(date +%F)}"
export SCRAPER_OUT="${SCRAPER_OUT:-$DATA/scrape}"
export HF_HOME="${HF_HOME:-$DATA/model-cache}"
# Keep library parallelism within the scheduler allocation (one CPU by default).
export OMP_NUM_THREADS="${NSLOTS:-1}" MKL_NUM_THREADS="${NSLOTS:-1}" OPENBLAS_NUM_THREADS="${NSLOTS:-1}"
export TOKENIZERS_PARALLELISM=false

ARGS=(--run-dir "$RUN_DIR" --from "${FROM:-scrape}" --to "${TO:-embed}")
[ -n "${CATS:-}" ] && ARGS+=(--categories "$CATS")
[ -n "${INTERNAL_DIR:-}" ] && ARGS+=(--internal-dir "$INTERNAL_DIR")
[ -n "${ONLY_NEW:-}" ] && ARGS+=(--only-new)

git rev-parse --short HEAD
.venv/bin/python -u -m data_pipeline.run_pipeline "${ARGS[@]}"
