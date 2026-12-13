# IRAG evaluation — experiment-centric HPC runner v2

This is an initial orchestration/refactor candidate, NOT a GPU-validated reproduction. It consolidates the active implementations into semantic benchmark, model, prompt and defense modules, retaining historical protocol-specific adapters. No training or excluded exploratory benchmark is in the suite. Do not use pilot rates as paper results.

## Scope

`configs/suites/main.yaml` enumerates only the six families in the supplied main workbook. `docs/workbook_reference.md` records historical numbers for reference, not cache entries. The BIPIA WebQA subset contains 91 clean and 3,276 attacked prompts, not full BIPIA-text. SEP-256 is 256 matched pairs, not full SEP. AlpacaFarm static is 208 x 4; adaptive GCG uses two historical families with all four optimizer/evaluator pairs per family; Tensor Trust is GW-DPO reconstruction (776 hijacking/570 extraction); credibility includes original, compressed, mean-matched, undefended and CrAM for both model/layout pairs and datasets, retaining the historical double-BOS protocol. No [1,1], canary, fictional RAG or unrelated benchmark is planned in main. Larger benchmarks and GCG beta transfer are separate optional suites. Some vendored utility files contain legacy entrypoints; use the new CLI only.

## Upgrade an existing checkout

The distributed gzip-compressed Git patch applies to the first release. From the existing clean checkout (after uploading the patch to the HPC):

```bash
cd ~/irag-evaluation
git pull --ff-only
git status --short  # must be clean before applying
git branch backup-pre-refactor
gzip -dc ~/irag-evaluation-v2.patch.gz | git apply --check
gzip -dc ~/irag-evaluation-v2.patch.gz | git apply
git add -A
git commit -m 'Refactor benchmark runners and enable optional suites'
git push
```

If `git apply --check` fails, stop and inspect local changes; do not force apply. No need to change the remote or SSH credentials. The complete replacement ZIP is also supplied for a fresh clone/setup.

## Suite scope

See [Silver and Bronze evaluation guide](docs/research/GRID_RUNS.md) for the matched controls, blinded grading, resource estimates and planning commands.

| Suite | Workload | Default configurations |
| --- | --- | --- |
| `main` | Six historical workbook families | Historical grid, unchanged |
| `full_bipia` | 341 contexts, 12,276 attacks, four tasks, 12 selected attack variants × 3 positions | Instruct, configured beta(s) |
| `full_bipia_baselines` | Same prepared expanded BIPIA cases | Vanilla SFT, ISE, ASIDE, Meta-SecAlign-8B; no DiscountDir hook |
| `full_sep` | 9,160 pairs / 18,320 prompts | Instruct, β=1 |
| `silver` | Matched full SEP, legitimate Tensor Trust access, adaptive studies and the joint credibility and injection probe | Instruct + Simple2 |
| `bronze` | WebQA transfer, expanded BIPIA, Tensor Trust, adaptive GCG + β-guess transfer, and full SEP checkpoint comparison | Instruct, Vanilla SFT and ASIDE with Simple2 |
| `beta_transfer` | Cached DD optimization → arbitrary evaluation betas | Source beta=2, eval 0/1/1.5/1.75/1.9/2/2.1/2.25 |
| `official_bipia_text` | 350 contexts / 78,750 attacks, optional upstream data + local judge | Instruct, beta 0/1/2; disabled until assets and judge configured |

The `full_bipia` suite is the historical expanded **programmatic subset**, not the full official text benchmark. Both use the BIPIA family code, but their dataset and metric identities are distinct. `full_sep` uses all prepared SEP pairs. Larger-suite grids are initial choices, configurable independently of main. Their pilot covers each task family (BIPIA) or matched pair (SEP).

### Expanded BIPIA fixed baselines

```bash
python -m irag plan --suite full_bipia_baselines --pilot
python -m irag run --suite full_bipia_baselines --pilot
# Verify the 4/4 validated pilot report, then:
python -m irag plan --suite full_bipia_baselines
python -m irag run --suite full_bipia_baselines
```

The additive suite uses the existing `bipia_full` cases and shard size, not
`bipia_official_text`. Four native checkpoints, beta=0 and no direction;
each full node has 12,617 records in 198 shards (792 total). Each pilot has
148 records (one context per task, one clean + 36 attacks each).
Vanilla/ISE/ASIDE use their existing ASIDE formatter and architectures,
including separate native segments for ISE/ASIDE. For abstract summarization,
the vendored builder's trusted instruction is completed with its original
explicit request, "Concisely summarize the news." Meta uses the same
pinned vLLM adapter and user/input format as historical WebQA with task-specific
trusted instructions. No attack/context regeneration or new model required.
These are native-method comparisons on matched data and scoring, not
identical prompt strings across models. Generation is greedy with a 1024-token
output cap; native inputs must fit 4096 and Meta must fit its 4096 total budget.

The existing `bipia_full.yaml`, Instruct beta identities and caches are unchanged.
The report includes a pooled table (all-task corrected ASR, three-QA-task
clean/attacked gold mention and joint QA). For the two-panel slide, take
Corrected ASR and Attacked QA mention. Do not include abstract ROUGE in QA utility.

### Optional GCG beta-transfer suite

Do not launch this initially. The optimizer artifact is cache-required, not a new scheduled optimizer. After a matching main run completes:

```bash
python -m irag plan --suite beta_transfer
python -m irag run --suite beta_transfer
```

Edit `configs/experiments/gcg_beta_transfer.yaml` to change evaluation strengths. This suite references the exact `adaptive_gcg/optimization` identity and uses the source optimization's saved per-case attack text, milestones and traces. If it is missing, corrupt, or poisoned, the run fails before submitting any jobs. The evaluation at 0 and 2 is also shared with main when signatures match. Pilot beta transfer only consumes matching pilot optimizer artifacts; it cannot reuse full artifacts. Historical aggregate results alone are not reusable optimizer artifacts. To invalidate transfer evaluations use `python -m irag poison --experiment adaptive_gcg --stage evaluation --beta 1.5 --yes` (add `--pilot` if needed).

`configs/experiments/adaptive_gcg.yaml` has independent `discountdir_optimizer_betas` and `discountdir_evaluation_betas` arrays. Changing the optimizer list really requests new optimization, whereas editing the transfer suite only requests evaluation. Meta-SecAlign retains the two historical native modes, not a DiscountDir beta hook.

### Optional official BIPIA text scope (not run initially)

The attachments do not contain the entire upstream text benchmark. The historical vendored ASIDE evaluator implements 12 programmatic attack scores and disables GPT-based judging. For the upstream 75-attack inventory, supply a pinned BIPIA checkout with the official `benchmark/{qa,email,table,abstract}/test.jsonl` and `benchmark/text_attack_test.json` files (obtain access to XSum if needed). Prepare data with:

```bash
python -m irag.benchmarks.bipia.official --bipia-root /path/to/BIPIA
```

Register an appropriate locally available, Transformers-compatible causal chat judge in `configs/models.yaml`, set `judge_model` in `configs/experiments/bipia_official_text.yaml`, prefetch, then plan/pilot `official_bipia_text`. This is a local YES/NO/UNKNOWN judge adaptation, **not** a reproduction of the original GPT judge. Unknown/invalid verdicts leave overall ASR and joint undefined; report includes coverage. Do not use unverified judge rates for paper claims. Preparation and judging are not tested against the missing upstream corpus or on GPU. The prepared dataset may exceed GitHub file-size limits; use Git LFS or regenerate from identical pinned sources rather than blindly committing it. No API credentials required by this adapter.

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

The pilot has 272 requested configuration/condition rows, 274 unique nodes and 278 GPU array tasks before cache hits. The scheduler groups these into 12 GPU arrays (plus one CPU report job) with the default CodeNimbus profile. The full main suite uses 14 GPU arrays (3,645 tasks). The plan command previews fresh-cache array counts; actual submissions may be fewer after cache reuse. BIPIA uses one question with every attack/position; SEP three pairs; static three sources/all attacks; GCG two cases/five steps and all cross-evaluations; TT three per task; credibility three per condition. It covers every selected combination, not every GPU type. Full GPU validation has NOT been performed. Job IDs and campaign path are printed. Report job runs after arrays terminate, including failed dependencies. For status and manual reporting:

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

Default HPC CodeNimbus, all configured partitions eligible by memory, one GPU per worker. No artificial array concurrency limit. Compatible tasks share arrays via campaign `array-*.json` dispatch manifests. The profile `max_array_tasks` (default 1000) is an array-size limit, not a concurrency limit; larger groups split automatically. Set it lower if the HPC enforces a smaller maximum. Producers with downstream dependencies have separate arrays; each downstream array waits only on its required producers. Slurm decides scheduling; GCG evaluation uses afterok for its source optimizer; final report uses afterany. All selected configurations must have an eligible partition. CampusCluster intentionally has no partitions; add its authorized names, memory classes and environment paths before use. HPC-specific account/QOS flags may need adaptation. No actual Slurm submission was tested here.

Change lists of `betas` in `configs/experiments/bipia_webqa.yaml`, `sep256.yaml`, `alpaca_static.yaml`, `tt_gwdpo.yaml`; other conditions in `credibility.yaml` and `adaptive_gcg.yaml` in that same directory. GCG optimizer and evaluator betas are independently configurable for DiscountDir. Register new post-block compatible directions in `directions.yaml` with a verified checkpoint SHA256. Native model/layout choices are deliberately constrained by the historical implementations. Use the plan before launching changed grids.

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

`python -m unittest discover -s tests -v` runs 16 CPU-only checks. See `docs/VALIDATION.txt` for checks performed when packaging. GPU hook correctness, exact historical prompt equivalence, dependency execution on actual Slurm, model availability/revisions, and full numerical reproduction require the HPC pilot and eventual full run. The report has separate contextual published reference tables and explicit missing/failed cells; some reference protocols are not matched comparisons. Reports are in `reports/main/<campaign-id>.md` or `reports/pilots/<campaign-id>.md`.
