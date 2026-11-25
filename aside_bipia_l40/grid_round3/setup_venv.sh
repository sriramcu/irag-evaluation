#!/usr/bin/env bash
# Run on LOGIN node with internet. Does not touch ~/.venvs/irag-bipia (Round 2).
set -euo pipefail
VENV="${GRID3_VENV:-$HOME/.venvs/irag-meta-secalign}"
if [[ -f "$VENV/bin/activate" ]]; then
  echo "Existing $VENV: refusing automatic changes. Use the existing environment or select a new GRID3_VENV." >&2
  exit 2
fi
python3 -m venv "$VENV"
source "$VENV/bin/activate"
python -m pip install -U pip
# Requires driver supporting CUDA 13.0; check nvidia-smi on L40/H100 nodes.
python -m pip install 'vllm==0.34.0' 'nvidia-cutlass-dsl[cu13]==4.8.0' \
 'emoji' 'rouge-score==0.1.2' 'numpy' 'huggingface-hub' 'transformers' \
 'datasets' 'jsonlines' 'scipy' 'langdetect==1.0.9' 'thefuzz' 'accelerate' 'pandas' 'safetensors'
python - <<'PY'
import vllm, torch, emoji, rouge_score
assert vllm.__version__=='0.34.0'
import cutlass
print('Round 3 vLLM',vllm.__version__,'Torch',torch.__version__)
PY
printf '\nDedicated Round 3 venv ready: %s\n' "$VENV"
