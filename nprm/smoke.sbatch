#!/bin/bash
#SBATCH --partition=gpu-h100-dchen,gpu-l40-dchen
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48G
#SBATCH --time=00:04:50
#SBATCH --job-name=irag-nprm-dev
#SBATCH --output=nprm/runs/%j.log
set -euo pipefail
export CUDA_MPS_PIPE_DIRECTORY="/tmp/irag_disabled_mps_${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID:-0}"
export HF_HUB_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
cd "$SLURM_SUBMIT_DIR"
exec "$HOME/.venvs/irag-meta-secalign/bin/python" -u nprm/run.py "${1:?profile}" --execute "${2:?signature}" "${@:3}"
