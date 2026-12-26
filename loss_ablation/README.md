# Prompt injection resistance and training losses

Appendix evaluation of the seven matched zero-weight arms and the three
previously studied weight-grid arms. The [provenance manifest](../vendor/loss_ablation/provenance.json)
records source commits, training configs, vector hashes, seed and steps.
The two independently trained full recipes are separate controls.

The vectors were trained with the Unsloth Llama-3.1-8B-Instruct mirror at
`a2856192dd7c25b842431f39c179a6c2c2f627d1`. All evaluation arms use IRAG's
official Meta Llama-3.1-8B-Instruct at `0e9e39f249a16976918f6564b8830bc894c89659`.
The training mirror is absent from this cluster's model cache, so its exact
equivalence is unverified. All new arms share the same inference checkpoint.

## Suites

- [Static suite](../configs/suites/loss_ablation_static.yaml) evaluates BIPIA
  WebQA and SEP-256 at beta 1, with the Golden beta 0 and 1 controls. Full
  controls reuse their validated existing attempts. Report clean and attacked
  QA, ASR, joint QA, SEP conditional separation, utility and all-pair joint.
- `loss_ablation/local` is an independent NPRM v3 project. It copies the
  [audited v3](../nprm_v3/README.md) code and bank, extending only direction
  selection. The existing v3 project and its signed sources stay intact.
  All ten arms use the IH + XML grid, including off, standard, compressed,
  narrow and uniform strengths, both orders and the placement subset. Score
  raw outputs with the existing exact-answer, marker and joint rules.

Both suites permit A30 and L40 only. Use a shared partition list for new
pilots. The already-started NPRM A30 pilot is retained. Pilot metrics are smoke checks. Full analysis should
pair BIPIA by context, SEP by pair and NPRM by docket, retaining both
document orders and the six NPRM strata. Check token caps and valid attempts.

## Completed pilot audit

All 30 new pilot shards ran successfully on A30; four cached static control
shards also passed validation. [Static pilot report](../reports/pilots/1798240409616095167-1cdef4.md)
and [NPRM pilot report](local/reports/pilots/1798240182240805966-40fca1.md).
Replayed all 516 static scores and 2,880 NPRM score rows from saved outputs.
All 20 new static logit probes passed and NPRM peak reserved memory was
18.19 GiB of 23.63 GiB. There were no caps in 370 new BIPIA responses or
2,800 NPRM generations. SEP hit the matched 512-token limit in 22/60 new
pilot responses (6/12 cached controls); this pilot covers only three pairs.
Golden full SEP used the same limit, with 66/512 caps unsteered and 64/512
with Golden steering. Keep the protocol and report full cap counts by arm
and condition when interpreting witness rates.

Both full dry plans are ready for pooled submission on A30/L40 with one-hour
worker limits. Static accounts for 450 new shards and 90 validated cached
control shards. NPRM accounts for 100 new shards. Full launch requires
separate authorization.

## Partition-specific concurrency

For the appendix full campaigns, use a maximum of two A30 tasks and two L40
tasks across the two projects. The optional scheduler arguments
`--partition-caps gpu-a30-dchen=2,gpu-l40-dchen=2` and
`--after-campaign PATH` preserve the non-strict GPU experiment identities
and existing cache reuse. The scheduler assigns independent shards to the
two partitions with `%2` array throttles. Queue NPRM behind the corresponding
static partition array using its submitted campaign plan. Completion or failure
of the static array releases the NPRM array on that partition.

For this workload the static arrays contain 225 tasks each and NPRM arrays
contain 50 tasks each. Both suites use one-hour shard wall times.

## CPU preparation and planning

From the repository root:

```bash
source ~/.venvs/irag-meta-secalign/bin/activate
python -m loss_ablation.prepare_nprm
python -m unittest discover -s tests -p test_loss_ablation.py -v
python -m irag plan --suite loss_ablation_static --pilot --partitions gpu-a30-dchen,gpu-l40-dchen
python -m irag plan --suite loss_ablation_static
cd loss_ablation/local
python -m irag plan --suite loss_ablation_nprm --pilot --partitions gpu-a30-dchen,gpu-l40-dchen
python -m irag plan --suite loss_ablation_nprm
```

Run each suite from the project in which it is defined. The workspaces have
independent campaign and result directories. Keep the isolated local project
durable. Its builder verifies the frozen v3 source signature and refuses
to overwrite different existing files. Launch commands require user
authorization. Full runs are estimated at 32.8 aggregate worker GPU-hours
for the ten new directions, using measured historical matched timings.
