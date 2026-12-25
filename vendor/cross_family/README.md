# Cross-family credibility experiments

`configs/suites/cross_family_all.yaml` runs the main cross-family comparisons.
The Qwen-only and Gemma-only suites select one model each. The optional
`cross_family_nprm_plain` suite is the matched plain NPRM prompt ablation.

- Credibility QA uses Golden's NQ 300 and TriviaQA 900, inline prompt,
  GPT scores (1–3 fake passages), ideal scores, and low-only/removed controls.
  Methods: undefended, standard, compressed, mean-matched.
- Credibility Attack Benchmark uses Purab's main-table cases: 3,900 of the
  checked-in 4,500 (excluding flip and swap) and the 900 only-source cases
  derived by changing the score of the answer-bearing passage to 2, 3 or 4.
  The six model-dependent methods use the upstream prompt and answer-mention
  adjudication. CAG-7B remains its own published/previously evaluated checkpoint.
  The original Llama NQ CrAM head count is 894; David's model-specific head
  selection reuses 894 Qwen and 237 Gemma selected heads. Ambiguous responses are
  settled with the pinned Llama-3.1-Instruct judge (and raw outcomes retained).
- NPRM v3 reuses the exact prepared, audited 300-docket bank, inputs, conditions,
  aliases and scoring code under `nprm_v3/local`. The main suite uses IH + XML.
  Its signed sources and inputs are copied into each fresh campaign snapshot.

The new model entries are manually registered with `scripts/register_cross_family_model.py`.
Qwen loads its pinned local snapshot. Gemma loads the converted causal LM from
David's `make_gemma3_text.py`. Artifact and tokenizer hashes are recorded in the
model lock and local manifest. Gemma's source revision is pinned locally and
confirmed by David as the training source (v51). Never run the full model conversion from an
unpinned remote model ID.

CPU verification: `PYTHONPATH=. python scripts/preflight_cross_family.py` and
`python -m unittest discover -s tests -v` in the configured credibility environment.
The restricted suites allow only A30 and L40. Both same-model GPU-class pilots
use identical batch sizes and independent strict-GPU signatures. The main plan
uses both partitions without a concurrency cap. Each worker uses one GPU with
MPS bypass. Pilot results are smoke checks and do not populate full result caches.
