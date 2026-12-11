# Golden suite: pre-launch summary

Point-in-time read-only preparation; this document does not authorize a full run. Suite: `configs/suites/golden.yaml`. As of the audit, the queue for `sriramc2` was empty. Recheck all states immediately before a launch.

## Cache and submission preview

The full plan has 144 display rows, 142 unique nodes and 3,530 fresh-cache tasks. Exact full attempt validation found 112 complete reusable nodes / 2,672 shards and 30 nodes / 858 shards with no exact attempt. The 30 comprise 17 direction configurations and 13 baseline configurations with historical reported results. No exact incomplete attempt was found for those 30, so this preview expects no resumed shards; active jobs or later attempts can change that.

If all 30 absent nodes are submitted, current array grouping would produce three GPU arrays, with no explicit concurrency cap, and one dependent CPU report job:

| GPU array | Tasks | Partitions | Per-task resources | Work |
| --- | ---: | --- | --- | --- |
| pi | 596 | A30, L40, H100 | 1 GPU, 4 CPUs, 48G RAM, 5:50 | 444 WebQA, 48 SEP-256, 104 Alpaca |
| meta / LoRA | 148 | L40, H100 | 1 GPU, 4 CPUs, 96G RAM, 5:50 | LIMO and Counseling WebQA, β=0 and 1 |
| meta / fixed | 114 | L40, H100 | 1 GPU, 4 CPUs, 48G RAM, 5:50 | Meta-SecAlign WebQA 37, SEP-256 8, Alpaca 26, Tensor Trust 43 |

The 112 cached nodes are 8 WebQA, 8 expanded BIPIA, 4 SEP-256, 4 Alpaca, 4 Tensor Trust and 84 credibility. Four completed WebQA appendix conditions are included. See `GOLDEN_CACHE_AUDIT.md` for identity and baseline detail.

## Cost and preparation

Estimate ~40–50 aggregate worker GPU-hours if all 30 missing nodes run, including ~15–20 GPU-hours for the 13 baseline nodes. This is an approximate extrapolation from prior Instruct and Vanilla/ASIDE timing, not a scheduler reservation or wall-clock estimate; Meta, LoRA and native-model generation lengths may differ. It excludes pilots, queue time, report, retries and semantic judging. The already completed validation pilots used ~0.36 new GPU-hours separately.

The focused pilot report `reports/pilots/1796966014058725071-a23621.md` validated 30/30 nodes, comprising 17 new pilot nodes and 13 cached older baseline pilots. All 17 new direction tasks logged nonzero logit shifts. Cached baseline pilot source differed from current source, so not every baseline path was freshly exercised. All seven required model snapshots and three Python environments were present at the check; four Simple2 vectors matched both hash manifests. Both generated pilot scripts had the required MPS bypass immediately after strict shell setup.

## Decisions and caveats before launch

- The 13 missing exact baseline nodes have historical reported results, but the availability and equivalence of their underlying artifacts has not yet been established. Decide how to handle each based on that review; without changes to the candidate suite, the launcher will submit those nodes, not import historical summaries.
- Of the 112 validated full cached nodes, 104 record a source hash different from or absent relative to the present `irag`/`vendor`/`seplib` source hash; 8 match. Under the existing manual POISON policy they are reused with a warning. A source-hash difference alone does not prove invalidity, but inspect relevant changes before relying on their comparability. Do not invalidate existing caches as a convenience.
- Teammate CrAM and published references are external evidence, not scheduled nodes. Present relevant available comparisons with provenance and protocol differences.
- Fresh full and pilot plans succeed; queue, cache identities, asset hashes, environments, and actual pending arrays must be rechecked immediately before any future submission. The suite does not set a concurrency cap. No full golden campaign has been launched.

## Submission

Full golden campaign `1796967037098905773-21e0dd` submitted: arrays 38083 (596 tasks), 38084 (148), 38085 (114), report job 38089. The launch recorded 112 cached nodes and 30 new nodes. All three array scripts set the MPS bypass immediately after strict shell setup. Check live status and validate the completed report before citing results.
