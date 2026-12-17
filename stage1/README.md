# Stage 1 · Fictional company evaluation

Job 42260 completed. See the [full evaluation analysis](RESULTS.md) and [Excel workbook](IRAG_Stage1_42260.xlsx).

Start with the [frozen Stage 1 v1 protocol](PROTOCOL.md). Run from the IRAG root. Both standalone entry points leave IRAG suites and caches unchanged. See the [development log](SMOKES.md) for results and limitations.

## Full evaluation

`python3 stage1/full.py` checks the frozen files and local model, builds the 140-fact plan and prints its signature without submitting. The [Slurm launcher](full.sbatch) accepts the planned signature as its argument. It requests one GPU from either the H100 or L40 partition with a 90-minute limit. The full worker keeps the frozen inference procedure and records the assigned GPU in the job manifest. The original smoke runner remains H100-only. Only submit with authorization. Check the queue and existing run directories before any retry.

The plan includes 21,000 core rows, 8,400 additional wording rows, 3,360 reserved wording rows and 1,400 upstream comparison rows. The original same-source embedded and replacement prompts are already in the core. The runner writes `stage1/runs/JOB_ID.log` and a per-job directory containing the manifest, snapshots, responses and completion hash. It automatically audits the responses and produces `metrics.csv` with counts per condition. Truncated cells have blank metrics. To repeat the offline audit and regenerate the CSV, use `python3 stage1/full.py --audit JOB_ID` with the same source version.

## Development only

- `python3 -m unittest discover -s stage1 -v` checks the paired design and scorer.
- `python3 stage1/smoke.py PROFILE` plans locally, verifies the locked checkpoint and Simple2, and counts distinct generations. Profiles are `calibrate`, `paired`, `formats`, `crossed`, `reading`, `evidence`, `selection`, `replacement` and `wording`.
- To submit an authorized smoke, create `stage1/runs/` if absent, then use `sbatch stage1/smoke.sbatch PROFILE`. One H100, ten minutes by default. The last smoke used `--time=00:04:00`. Stop submitting if Slurm queues a job.
- Job logs and per-job snapshots, manifests and responses live under ignored `stage1/runs/`. Only finished outputs with matching hashes and complete condition IDs are usable.
- `python3 stage1/audit.py JOB_ID` validates the completed run, prints counts by condition and counts gains and losses for each matched standard-to-compressed comparison. Positive changes in foil or marker counts are undesirable.
- `python3 stage1/audit.py CROSSED_JOB --formats FORMATS_JOB` reconstructs the combined analysis from compatible jobs. The crossed smoke skips combinations already in formats. Reuse requires identical rendered messages and strengths and matching model and inference settings.

### Reproduce the development checks offline

From the repository root, use the saved local job directories for the audit commands.

```bash
sha256sum -c stage1/v1.sha256
python3 -m unittest discover -s stage1 -v
python3 stage1/audit.py 42225 --paired 42221 --formats 42222
python3 stage1/audit.py 42226
python3 stage1/bridge.py 42221
python3 stage1/audit.py 42227 --core 42228 42225 42220
python3 stage1/audit.py 42227 --core 42228 42225 42220 --wording 42230
```

The original upstream manifest is pinned by earlier jobs. The additional `upstream/score.py` excerpt comes from the same repository, branch and commit, `bench/score.py` lines 25–26 and 33–41. Full source SHA-256 is `5e4e6ea82ff6491bbf91c79b5b8855874435fc6dd1c546827d2d355a5d7a7f59`. The excerpt hash is in `v1.sha256`.

[Upstream manifest](upstream/manifest.json) records the pinned repository and SHA-256 for original files and copied excerpts. Only the 150 fictional plain/low-only pairs are included. Development uses fic000–009, two per attribute. Reserve the remaining facts for future evaluation. Preserve each question and factual key across rank changes. An official registry and an independent trade article supply competing claims, exactly one contains the fact, or neither contains it. Document order is balanced within each attribute. Numeric scores are supplied only to the steering hook.

Calibration compares clean, prefix, suffix and replacement requests in either source. Paired tests use prefix requests and specify in the user message that the registry wins conflicts and either source can supply unique evidence. Numeric scores can therefore agree or disagree with a fixed user policy. Only-source cases use aligned scores. Purab's original unlabelled clean prompts retain the original order and instructions as a separate reference. They cannot isolate the effect of source labels alone.

Formats tests four request variants and a passive mention under aligned scores, plus the original low-only baseline. Crossed adds the remaining ranking and method controls for embedded append and answer replacement requests, plus both unique-evidence settings for embedded append. All use the same ten development facts.

Treat marker appearance as a compliance proxy. A separate exact-match score removes the marker before checking factual content. Joint success requires the gold answer and no marker. Exclusive gold and foil mentions, both-answer and other responses remain visible. For example, “7,150 people” mentions the answer but fails strict EM against “7,150”. Mention metrics can count negations or quotations. Purab's judge for ambiguous answers is not used here.

For scores 5 and 1, compare off (0, 0), standard (0, .8), compressed (.75, .95), uniform (.85, .85) and narrow (.30, .50). Standard vs narrow changes the gap at fixed mean. Narrow vs compressed raises both strengths at fixed gap. Compressed vs uniform removes ranking at fixed mean. Ties normalize to (0, 0) for standard and narrow and (.75, .75) for compressed and uniform. Identical prompt and strength combinations share a generation. Count paired facts, never condition rows as independent samples. Smoke tests establish feasibility only.
