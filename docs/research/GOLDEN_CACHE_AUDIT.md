# Golden suite cache audit

Read-only audit of `configs/suites/golden.yaml`, December 11, 2026 UTC. This is a point-in-time inventory, not a launch authorization. Planning used the current lock, asset and direction manifests and the default CodeNimbus profile without strict GPU identity. The full plan has 144 display rows, 142 unique nodes and 3,530 shards on a fresh cache; the pilot plan has 142 unique nodes and 142 shards. Fresh-cache planning is not the work that would actually be submitted.

For each planned full node the audit checked all attempts under its exact `results/<benchmark>/<stage>/<signature>/` directory using `irag.core.valid_attempt` with no dependencies. This verifies identity, manifest and dependency agreement, COMPLETE, shard count, SHA-256 and record indices. An absent exact attempt is not evidence that historical work never happened. No historical attempt was imported, modified, poisoned or deleted.

| Benchmark | Valid nodes / shards | Exact attempts absent / shards |
| --- | ---: | ---: |
| BIPIA WebQA | 8 / 296 | 17 / 629 |
| Expanded BIPIA | 8 / 1,584 | 0 / 0 |
| SEP-256 | 4 / 32 | 7 / 56 |
| AlpacaFarm static | 4 / 104 | 5 / 130 |
| Tensor Trust | 4 / 172 | 1 / 43 |
| Credibility QA | 84 / 484 | 0 / 0 |
| Total | 112 / 2,672 | 30 / 858 |

## Missing exact identities

The 17 unevaluated direction nodes are:

- WebQA Vanilla + Instruct Simple2 β=.5/.75/1; Vanilla + Vanilla Simple2 β=.5/.75; ASIDE + Vanilla Simple2 β=.5/.75; ASIDE + ASIDE Simple2 β=.5/.75; LIMO + Instruct Simple2 β=1; Counseling + Instruct Simple2 β=1 (11 nodes).
- SEP-256 Vanilla + Vanilla Simple2 β=.75/1 and ASIDE + Vanilla Simple2 β=.75/1 (4 nodes).
- AlpacaFarm static Vanilla + Vanilla Simple2 β=1 and ASIDE + Vanilla Simple2 β=1 (2 nodes).

The 13 absent exact baseline nodes are WebQA Vanilla, ASIDE, LIMO, Counseling, ISE and Meta-SecAlign; SEP-256 Vanilla, ASIDE and Meta-SecAlign; AlpacaFarm static Vanilla, ASIDE and Meta-SecAlign; Tensor Trust Meta-SecAlign. All are β=0. Historical full results for these baselines are described in the handoff: BIPIA WebQA initial five-model and LoRA sections (v16 lines 1248–1282), Meta-SecAlign Round 3 (lines 752–768), SEP-256 and AlpacaFarm consolidations (lines 630–649), and Tensor Trust consolidation (lines 668–670). These historical summaries and archives are not automatically valid attempts under the current planner's exact identities. Their underlying artifact availability and protocol compatibility must be checked before deciding whether to use, import or rerun them; do not silently relabel them as cache hits.

The valid WebQA nodes are four Instruct rows and all four completed β=1 Vanilla/ASIDE checkpoint–direction combinations. The Vanilla + ASIDE Simple2 β=1 row was added to the golden scope after the original audit; its exact signature `699a078cb239d5fb6f83572f5672b739c985bab0936953fd915997ec86d03520` independently validates. The totals above include that row.

All eight expanded-BIPIA nodes and 84 credibility nodes match valid cached attempts. Credibility's teammate CrAM comparison remains external report evidence, not a generated node in this suite. Published reference results likewise do not create scheduler nodes. Cache validation establishes artifact integrity and matching identities, not semantic comparability to other protocols.

Recheck caches, model paths and active jobs immediately before any future launch; source-code changes alone do not invalidate COMPLETE caches. This inventory does not authorize pilots or full computation.

## Golden validation pilot

Campaign `1796966014058725071-a23621`, Git `9e0f727245dc55b602207086e0f5365122aed33f`, used `configs/suites/golden_validation.yaml` (pilot-only). The report validated 30/30 nodes, and an independent `valid_attempt` check confirmed each; all pilot response fields were nonempty. Seventeen direction configurations were newly executed (arrays 38065 and 38066); the 13 baseline pilots reused existing caches. New worker time was approximately 0.356 GPU-hours, excluding queue/report time. Each new task logged a nonzero direction logit shift, including both LIMO and Counseling. Their L40 pilot loaded the locked Instruct base, and the PEFT adapter path was exercised. The report is `reports/pilots/1796966014058725071-a23621.md`; pilot outcomes are checks, not performance estimates.

The cached baseline pilots emitted source-hash mismatch warnings: one originated at Git `4f46ce0351b84123bc6a2cbd307ad0e595e80efc`, the remaining 12 at `ee0d0ef1d29159c7ff5e286e9648c1ef386e078b`. They validate against their exact pilot identities, but do not prove that every baseline was freshly exercised against the current source. Current source includes changes since those commits; baseline path equivalence and historical full artifacts remain to be reviewed when deciding whether to rerun baselines. The cache policy does not automatically invalidate completed results on source changes. No cache was invalidated.

Before pilot launch all seven model snapshots (Instruct, Vanilla, ASIDE, ISE, Meta-SecAlign, LIMO and Counseling) matched their lock revisions and were present in the local cache; four registered Simple2 vector hashes matched both manifests. Both submitted array scripts set `CUDA_MPS_PIPE_DIRECTORY` immediately after `set -euo pipefail` and contained no explicit concurrency cap. The full golden suite has not been launched.
