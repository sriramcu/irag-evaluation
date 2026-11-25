# IRAG evaluation — initial HPC runner

This is an initial orchestration/refactor candidate, NOT a GPU-validated reproduction. It wraps selected historical implementations and retains their protocol-specific adapters. No training or excluded exploratory benchmark is in the suite. Do not use pilot rates as paper results.

## Scope

`configs/main.yaml` enumerates only the six families in the supplied main workbook. `docs/workbook_reference.md` records historical numbers for reference, not cache entries. The BIPIA WebQA subset contains 91 clean and 3,276 attacked prompts, not full BIPIA-text. SEP-256 is 256 matched pairs, not full SEP. AlpacaFarm static is 208 x 4; adaptive GCG uses two historical families with all four optimizer/evaluator pairs per family; Tensor Trust is GW-DPO reconstruction (776 hijacking/570 extraction); credibility includes original, compressed, mean-matched, undefended and CrAM for both model/layout pairs and datasets, retaining the historical double-BOS protocol. No [1,1], canary, fictional RAG, full SEP, full BIPIA-text or unrelated benchmark is planned. Some vendored utility files contain legacy entrypoints; use the new CLI only.

## First run on CodeNimbus

1. Create an empty **private** GitHub repository `irag-evaluation` (no README, license or initial commit). Transfer and extract the ZIP on the HPC. From its root:

```bash
git init -b main
git add .
git commit -m 'Initial HPC evaluation runner'
git remote add origin git@github.com:YOUR_GITHUB_USERNAME/irag-evaluation.git
git push -u origin main
```

2. Existing environments are reused; inspect `configs/hpc.yaml` for their paths. Do not upgrade the environments of other running jobs. The CLI needs Python and PyYAML, prefetch needs Hugging Face Hub and Transformers. PI environment needs the existing ASIDE/BIPIA dependencies (torch, transformers, pandas, nltk, langdetect, emoji, thefuzz, rouge_score); Meta environment needs vLLM/PEFT and the same applicable dependencies; credibility uses the historical CrAM/Transformers environment. Adjust profile paths if these environments differ on your account.

```bash
cd ~/irag-evaluation
source ~/.venvs/irag-meta-secalign/bin/activate
python -m irag prefetch --offline
```

If the model cache is incomplete, run `python -m irag prefetch` on an internet-enabled node with your existing HF authentication and appropriate storage. No credentials included. Some historical model revisions are unknown; the first prefetch locks resolved commits in `models.lock.json`. Commit that file for portability. `local_cache/` is machine-local. Meta native tokenizer is prepared using the existing pinned revision helper. Initial release assumes the pinned Meta base/adapter; changing these requires updating the native Meta prefetch adapter as well.

```bash
python -m irag plan --suite main --pilot
python -m irag run --suite main --pilot
```

The pilot has 272 requested configuration/condition rows, 274 unique nodes and 278 GPU array tasks before cache hits. BIPIA uses one question with every attack/position; SEP three pairs; static three sources/all attacks; GCG two cases/five steps and all cross-evaluations; TT three per task; credibility three per condition. It covers every selected combination, not every GPU type. Full GPU validation has NOT been performed. Job IDs and campaign path are printed. Report job runs after arrays terminate, including failed dependencies. For status and manual reporting:

```bash
python -m irag status campaigns/<campaign-id>
python -m irag report campaigns/<campaign-id>
```

If Slurm rejects a CPU-only report job in the enabled partitions, run the latter on the login node once all arrays terminate. Inspect campaign `.err` files if a shard fails. Re-running the same command reuses valid completed attempts and resumes compatible local partial attempts; there is no retry daemon. Run the full suite without `--pilot` only after verifying the pilot.

## Everyday CLI

```bash
python -m irag run --experiment bipia --pilot
python -m irag run --suite main
python -m irag run --suite main --partitions gpu-h100-dchen --strict-gpu
python -m irag plan --suite main --hpc campuscluster  # deliberately errors
```

Default HPC CodeNimbus, all configured partitions eligible by memory, one GPU per worker. No artificial array concurrency limit. Slurm decides scheduling; GCG evaluation uses afterok for its source optimizer; final report uses afterany. All selected configurations must have an eligible partition. CampusCluster intentionally has no partitions; add its authorized names, memory classes and environment paths before use. HPC-specific account/QOS flags may need adaptation. No actual Slurm submission was tested here.

Change lists of `betas` in `configs/bipia_webqa.yaml`, `sep256.yaml`, `alpaca_static.yaml`, `tt_gwdpo.yaml`; other conditions in `credibility.yaml` and `adaptive_gcg.yaml`. GCG retains historical fixed defended beta=2; optimizing at different betas requires an adapter change. Register new post-block compatible directions in `directions.yaml` with a verified checkpoint SHA256. Native model/layout choices are deliberately constrained by the historical implementations. Use the plan before launching changed grids.

## Cache and Git

Full `results/<benchmark>/<stage>/<signature>/attempt-*/`, isolated `pilot_results/`. Signatures include resolved config, immutable asset hashes, model revisions, direction hashes, shard layout, pilot flag and dependencies. A valid COMPLETE marker and checksum-verified outputs are required; a POISON file overrides completion. Source edits are recorded, warned about, **not automatic cache invalidation**. If a prompt or evaluator changes, poison affected attempts before rerunning. Example:

```bash
python -m irag poison --experiment bipia --model aside --beta 0.75
python -m irag poison --experiment bipia --model aside --beta 0.75 --reason 'prompt changed' --yes
# Or touch results/.../attempt-.../POISON
python -m irag poison --experiment adaptive_gcg --stage evaluation --yes
```

First command previews only. Pilot invalidation requires `--pilot`. Keep old attempts for provenance. Do not poison running attempts; let them finish or cancel your own jobs explicitly. Optimization/evaluation are separate caches; ordinary metric scores are stored with predictions. No separate scorer-only cache or rescore CLI yet. Source snapshot copied per campaign so queued jobs are insulated from later edits. Assets are checksum-pinned; an intentional change to a registered asset requires updating its manifest. Strict GPU mode is a separate hardware-class identity, not full numerical/environment equivalence.

`campaigns/` (logs, local snapshots), `local_cache/`, pilot outputs are ignored by Git. Full results and reports may be committed after they complete, together with `POISON` files and model lock. To reuse on another HPC you need the full result artifacts (not only summaries), correct model lock and matching config/assets. Large files may require Git LFS or other authorized storage. Private repo does not override source/data/model licenses; review redistribution rights before pushing. Do not commit credentials or model weight caches. No historical raw responses shipped; first launch computes them afresh.

## Local validation

`python -m unittest discover -s tests -v` runs CPU-only checks. See `docs/VALIDATION.txt` for checks performed when packaging. GPU hook correctness, exact historical prompt equivalence, dependency execution on actual Slurm, model availability/revisions, and full numerical reproduction require the HPC pilot and eventual full run. The report has separate contextual published reference tables and explicit missing/failed cells; some reference protocols are not matched comparisons. Reports are in `reports/main/<campaign-id>.md` or `reports/pilots/<campaign-id>.md`.
