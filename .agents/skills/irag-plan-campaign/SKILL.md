---
name: irag-plan-campaign
description: Plan, inspect, monitor or troubleshoot IRAG Slurm campaigns, suites, GPU eligibility, cache reuse, dependencies or worker timing. Do not use to launch compute without explicit user authorization.
---

## Workflow
1. Read CURRENT and only relevant handoff sections via the index. Check `git status --short` and exact config/suite, HPC profile, model locks and direction manifests. Inspect `irag/core.py` for actual CLI/eligibility/identity rules.
2. For new conditions, use additive suite overrides if possible; avoid altering historical grids. Plan full and pilot with `python -m irag plan --suite NAME [--pilot]`. For a single experiment use `--experiment NAME`. Beta lists live in YAML; do not invent a run --beta flag. Summarize rows/nodes/shards, resources, arrays, caps, and cache-required dependencies. Plan is a fresh-cache upper bound, not actual submissions.
3. Distinguish base model and beta modes, exact GCG source optimizer vs evaluation-only transfer, model revisions, pilot/full and strict-GPU identity. Ensure no missing/poisoned upstream artifacts; never invalidate or rerun as a convenience.
4. With explicit launch authorization on CodeNimbus use the configured environments, verify assets/model cache and pilot first; inspect sample outputs and validated pilot report. Do not mix historical prompt protocols. If remote access absent, give commands to user.
5. For running campaigns inspect `campaigns/<id>/plan.json` narrowly and `array-*.json` mapping. Read-only `squeue -j JOBS`, `sacct -j JOBS --format=JobID,State,Elapsed,ElapsedRaw,Start,End,AllocTRES -P`, and `python -m irag status campaigns/<id>`. Status checks marker presence; report validates. Distinguish GPU array dependencies (afterok) from final report (afterany across tracked arrays). Filter actual Slurm task rows, not summary or job steps. Summarize per-node completed shards and elapsed times from validated .done files; queue/failure/finalization excluded. Partial timing/metrics are task- and resource-dependent, not wall-clock ETA; Slurm completion order differs from case order.
6. Only run `python -m irag run ...` or poison/cancel with explicit authorization. Preserve artifacts and report missing/failed separately. For completed results invoke the audit skill.
