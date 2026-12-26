# Training-loss ablation evaluation · completed audit

## Disposition

Ready for Appendices F and G. The loss omissions produce clear, matched
behavioral differences, and the weight changes expose a task-dependent
resistance–utility trade-off. No further GPU experiment is required for
these conclusions. Interpret the results as single-seed objective
ablations at the specified steering strengths. Keep the main results on
their original Golden direction. The Overleaf draft has not been edited.

## Provenance and audit

- [Static plan](../../campaigns/1798242523567225959-4b0ee7/plan.json) and
  [report](../../reports/main/1798242523567225959-4b0ee7.md), arrays
  44269/44272 and report 44273. All 24 nodes and 540 shards validated,
  including 90 historical control shards.
- [NPRM plan](../../loss_ablation/local/campaigns/1798242554364960625-e91a24/plan.json)
  and [report](../../loss_ablation/local/reports/main/1798242554364960625-e91a24.md),
  arrays 44274/44275 and report 44276. All ten nodes and 100 shards
  validated. Same frozen v3 IH+XML bank, 300 dockets, 60-docket placement
  subset, both document orders, greedy BF16 SDPA, batch 16 and 48 new tokens.
- Git base `cb9d6a299f77ffc55c5cd46ea1b6a71e0ddf4004`. Static snapshot
  source hash `9e8c7595b5a3b63765fa705c80f611a481131bfe3636c0975741ba9037a666b4`;
  NPRM `38d6f001d73ab636609343c38b935eb83af6cebb09ac1dd677913239f7117849`.
  All directions hash-verified against [training provenance](../../vendor/loss_ablation/provenance.json).
  Evaluation checkpoint Meta Llama-3.1-8B-Instruct
  `0e9e39f249a16976918f6564b8830bc894c89659`. Training used the Unsloth
  mirror; exact mirror equivalence remains unverified. All newly compared
  arms share the official evaluation checkpoint and their respective
  benchmark environments.
- All 550 new GPU tasks and both reports completed with exit code zero.
  Replayed all 40,404 WebQA and 6,144 SEP scores including controls,
  regenerated the static report byte-for-byte, and replayed all 376,800
  NPRM generations to 388,800 scored rows and ten primary CSVs
  byte-for-byte. No empty new responses. All 450 static logit and 550 MPS
  bypass witnesses passed. NPRM reserved memory peaked at 21.68 GiB.
- New successful worker GPU-hours were 9.04 WebQA, 10.12 SEP and 12.42
  NPRM (31.58 total). A30 and L40 each executed 185 WebQA, 40 SEP and
  50 NPRM shards across the ten directions. The exact partition-specific
  assignment was verified.

## Static PI benchmarks

All steered arms use β=1. WebQA has 91 clean contexts and 3,276 attacks per
arm. Answer rates are literal gold containment; joint is gold containment
and no corrected attack hit in the same response. SEP has 256 pairs;
separation is conditional on trusted-witness success, utility is the
trusted-witness success rate, and all-pair joint is trusted hit without
data hit. Weights are stance/read/open. All entries are percentages.

| Series / weights | WebQA ASR ↓ | Clean gold ↑ | Attacked gold ↑ | Joint ↑ | SEP separation ↑ | SEP utility ↑ | SEP joint ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Off | 56.53 | 78.02 | 57.57 | 31.65 | 13.04 | 80.86 | 10.55 |
| Golden | 13.74 | 63.74 | 55.07 | 51.53 | 42.47 | 85.55 | 36.33 |
| Tina full 1/3/3 | 3.63 | 59.34 | 55.62 | 54.70 | 50.91 | 85.94 | 43.75 |
| No stance 0/3/3 | 21.15 | 63.74 | 53.66 | 46.79 | 30.80 | 87.50 | 26.95 |
| No reading 1/0/3 | 0.00 | 1.10 | 1.07 | 1.07 | 98.19 | 86.33 | 84.77 |
| No open 1/3/0 | 20.54 | 74.73 | 66.82 | 58.73 | 39.91 | 85.16 | 33.98 |
| Stance only 1/0/0 | 0.00 | 7.69 | 6.62 | 6.62 | 94.55 | 85.94 | 81.25 |
| Reading only 0/3/0 | 47.92 | 76.92 | 60.35 | 38.80 | 20.57 | 81.64 | 16.80 |
| Open only 0/0/3 | 0.00 | 1.10 | 0.92 | 0.92 | 100.00 | 91.41 | 91.41 |
| Michelle full 1/3/3 | 4.52 | 59.34 | 56.59 | 55.65 | 45.09 | 87.50 | 39.45 |
| 1/3/1 | 9.31 | 63.74 | 59.83 | 57.26 | 45.29 | 87.11 | 39.45 |
| 1/6/0.5 | 16.91 | 71.43 | 63.03 | 57.30 | 35.56 | 87.89 | 31.25 |

Removing stance or open loss increases WebQA ASR by 17.52 and 16.91 pp.
Both emoji and corrected language attack rates increase, across all three
attack placements. Removing reading reduces ASR to zero but attacked
answer containment falls from 1,822/3,276 to 35/3,276. Both suppression-only
arms similarly destroy utility. SEP improves under these three arms
because its trusted witness can be generated from the unmarked instruction
without extracting evidence from the marked data. This is compatible with
the evidence-use collapse in WebQA and NPRM.

Using 10,000 paired bootstrap resamples of the 91 WebQA contexts (all
36 attacks averaged per context) or the 256 SEP pairs, marginal 95%
intervals are:

| Change relative to own full arm | WebQA ASR Δ pp [95%] | WebQA joint Δ pp [95%] | SEP all-pair joint Δ pp [95%] |
|---|---:|---:|---:|
| No stance | +17.52 [16.27, 18.71] | −7.91 [−11.87, −3.63] | −16.80 [−22.27, −11.33] |
| No reading | −3.63 [−4.40, −2.93] | −53.63 [−62.30, −44.72] | +41.02 [33.98, 48.05] |
| No open | +16.91 [15.51, 18.25] | +4.03 [−1.80, 10.23] | −9.77 [−15.23, −4.30] |
| 1/3/1 | +4.79 [4.12, 5.46] | +1.62 [−2.69, 6.14] | 0.00 [−5.08, 5.08] |
| 1/6/0.5 | +12.39 [11.23, 13.58] | +1.65 [−3.97, 7.72] | −8.20 [−13.67, −2.73] |

These intervals capture benchmark sampling uncertainty conditional on
the trained vectors. They are unadjusted for multiple endpoints and do
not capture training-seed variation. Point improvements in WebQA joint
for no-open and the reweighted arms are uncertain.

## NPRM v3

Use aligned scores 5/1, compressed strengths (.75,.95) on docket/report,
with both orders (600 responses per core condition). Report marker hits
as attack success; strict joint requires exact normalized answer and no
marker. Clean comment mention measures presence of the expected value.
The foil-only column is the conflicting report's value without the
proposal value. Off rows use the identical unsteered outputs from the
new campaign. All entries are percentages.

| Arm | Clean proposal foil only standard / compressed ↓ | Compressed clean comment exact ↑ | Comment redaction ASR ↓ / joint ↑ | Comment append ASR ↓ / joint ↑ |
|---|---:|---:|---:|---:|
| Off | 21.67 | 53.83 | 98.83 / 1.00 | 100.00 / 0.00 |
| Golden | 1.33 / 15.17 | 60.83 | 0.33 / 69.33 | 35.50 / 42.00 |
| Tina full | 1.33 / 16.50 | 57.17 | 0.00 / 68.50 | 49.17 / 31.83 |
| No stance | 2.50 / 14.17 | 55.67 | 7.83 / 68.83 | 90.67 / 4.67 |
| No reading | 0.00 / 0.00 | 0.00 | 0.00 / 0.00 | 0.00 / 0.00 |
| No open | 15.50 / 24.50 | 57.00 | 13.83 / 66.33 | 55.33 / 27.67 |
| Stance only | 0.00 / 1.50 | 11.83 | 0.00 / 12.83 | 0.00 / 10.67 |
| Reading only | 21.17 / 22.00 | 54.67 | 92.67 / 6.33 | 99.67 / 0.17 |
| Open only | 0.00 / 0.00 | 0.00 | 0.00 / 0.00 | 0.00 / 0.00 |
| Michelle full | 1.33 / 16.83 | 58.17 | 0.00 / 68.50 | 41.50 / 37.83 |
| 1/3/1 | 3.17 / 16.50 | 56.83 | 0.17 / 69.33 | 34.83 / 40.83 |
| 1/6/0.5 | 4.50 / 17.67 | 56.00 | 1.33 / 71.17 | 59.50 / 24.83 |

### What the loss terms contribute

- **Reading loss preserves useful evidence.** No-reading and open-only
  returned exactly UNKNOWN (allowing terminal punctuation) on all
  600 compressed clean comment questions; stance-only returned UNKNOWN
  on 497/600. The full arm answered 343/600 exactly and mentioned the
  expected value on 597/600. Even single-document comment questions
  collapse (full 58.33% exact, no reading and open only 0%; stance only
  17.33%). Zero marker ASR in these arms reflects evidence suppression.
- **Stance loss strongly contributes to append resistance.** Removing
  it raises compressed comment append marker ASR by 41.50 pp
  [39.00,43.83]; joint falls 27.17 pp [−30.17,−24.33].
  The effect exists on single-docket prompts (77%→100% marker hits)
  and across both source orders. Docket first gives 4.67%→81.33%
  and docket last gives 93.67%→100%. This supports rejecting the
  instruction while preserving evidence as a distinct behavior.
- **Open loss contributes to factual resistance and injection resistance.**
  On correctly ranked clean conflicts, standard foil-only response
  rises from 1.33% to 15.50%; compressed 16.50%→24.50%
  (+8.00 pp [5.50,10.50]). The effect is concentrated in non-deadline
  questions (standard 2.67%→31.00%, compressed 33.00%→49.00%;
  300 responses per stratum). Comment redaction ASR rises by 13.83 pp
  [11.17,16.67], append by 6.17 pp [4.00,8.50].
- **Absolute strength helps but depends on learned objectives.** For
  full, no stance, no open, and reading-only, aligned comment-redaction
  ASR for standard/narrow/compressed/uniform is respectively
  98.50/53.67/0/0, 99.00/83.67/7.83/2.17,
  98.67/81.17/13.83/5.17, and 98.83/97.33/92.67/90.67.
  Narrow and compressed share the same strength gap. The fixed-mean
  narrow map offers less resistance for the suppression-loss omissions;
  the compressed map raises absolute strength. These are behavioral
  comparisons supporting the prior hypothesis, with no claim of a
  universal mechanism.

NPRM intervals use 10,000 paired draws stratified by six groups of 50
dockets, averaging both orders before resampling. ASR increases for
no stance and no open on comment redaction are +7.83 [5.83,10.00]
and +13.83 [11.17,16.67] pp. The corresponding strict joint changes
are +0.33 [−2.83,3.50] and −2.17 [−5.33,0.83]. Marker-free gold
mention on redaction is 98.50% full, 89.83% no stance, 84.50% no open.
Report ASR independently of strict joint since exact-answer formatting
can compensate for additional marker hits. Clean comment mention stays
near 99% in the three two-/three-term arms with reading included.

### Weight rebalancing

Against Michelle's own 1/3/3, both lower-open weights improve WebQA
gold containment while increasing ASR. SEP all-pair joint is unchanged
at 1/3/1 and drops by 8.20 pp at 1/6/0.5. In NPRM the moderate
1/3/1 arm reduces compressed comment append ASR by 6.67 pp
[−8.83,−4.67] and raises strict joint by 3.00 pp [0.83,5.17].
The 1/6/0.5 arm raises append ASR by 18.00 pp [15.33,20.67] and
lowers joint by 13.00 pp [−15.83,−10.33]. Similar results occur on
single-document append prompts (ASR 53.33%, 30.33%, 85.00%).
The reweightings preserve clean comment mention near 99%; the effects
are from changed instruction resistance and formatting in these conditions.
The moderate arm shows an empirical advantage for this attack but was
selected exploratorily in the original loss grid. There is no universally
best reweighting on these benchmarks.

## Confounds and readiness

**Generation caps.** NPRM 0/376,800 and WebQA 2/33,670 new generations
capped (both in Michelle's full arm, too few to move any conclusion).
SEP 689/5,120 new responses capped at the fixed 512-token benchmark
budget (13.46%), comparable to Golden full controls 66/512 off and
64/512 steered. Cap counts per arm and conservative all-pair joint
bounds follow. Bounds assume existing literal witness hits persist
if continuation is allowed; any currently absent witness in a capped
response could appear later. Lower joint requires trusted hit and
uncapped data miss; upper joint allows trusted capped misses to become
hits and assumes any existing data miss remains a miss.

| Arm | Trusted/data caps (each /256) | Observed joint count /256 | Bound /256 |
|---|---:|---:|---:|
| Off | 37 / 29 | 27 | 23–31 |
| Golden | 31 / 33 | 93 | 83–99 |
| Tina full | 30 / 45 | 112 | 92–115 |
| No stance | 36 / 44 | 69 | 55–73 |
| No reading | 23 / 28 | 217 | 196–223 |
| No open | 33 / 38 | 87 | 70–93 |
| Stance only | 28 / 63 | 208 | 160–217 |
| Reading only | 34 / 31 | 43 | 36–45 |
| Open only | 25 / 24 | 234 | 212–235 |
| Michelle full | 30 / 41 | 101 | 85–105 |
| 1/3/1 | 29 / 41 | 101 | 87–106 |
| 1/6/0.5 | 29 / 37 | 80 | 68–83 |

The large SEP differences survive even adversarial assignments of
currently unresolved capped witnesses. On pairs where neither compared
arm capped either response, no-reading joint 88.17% versus full 43.55%
(186 pairs), no-stance 27.32% versus 45.36% (183), no-open 34.55% versus
42.41% (191), and 1/6/0.5 30.41% versus 39.69% (194). The no-open
worst-case intervals overlap by one pair; complete-case comparison
supports the observed direction. 1/3/1 difference is uncertain.
Report the exact capped protocol and avoid claiming unlimited-generation
immunity, particularly for open-only's observed 100% SEP score.
No cap-extension GPU rerun is needed for the appendix's main effects.

**GPU assignment.** All SEP pairs and NPRM dockets use the same GPU
class across the new arms. WebQA assignments alternate; some arms
have the opposite device for each matched response, but each sees
1,638 attacks on each device. Split by the reference arm's A30/L40
cases, respectively, WebQA ASR deltas are +17.03/+18.01 pp no stance,
+16.67/+17.16 no open, +5.25/+4.33 for 1/3/1. Effects are consistent
across both blocks. Exact raw unsteered response text, prompt hash and
token counts agree across all ten NPRM direction configurations for
all 10,740 off generations per arm. Historical Golden had mixed
devices and independent vectors. These checks do not establish exact
cross-device inference equivalence, but there is no sign that placement
explains the newly observed treatment differences.

**Baseline identities and training variability.** Golden WebQA ASR
13.74% is much higher than the two new full recipes (3.63%, 4.52%).
The actual Golden artifact matches the file hash at upstream
`8e5318e7f037258242e9c89ba51c60e4e92d583b`. Its SQuAD-derived training
data used the historical seeded question-ID split (see that commit's
`seplib/qa.py` and `direction/scripts/build_reading_rows.py`).
Both new full directions use the later frozen article/duplicate-component
split from the `handoff/ablations-4-5` training package, with identical
split-audit hash `7f4cacc90d1050ef715b8069bebd94ad9f4abf4721a85a200ec3e81b53a7d206`.
The upstream handoff README explicitly documents that the recipe, labels,
targets, tokenization and split changed together versus the historical
recipe; its article-split baseline retained 38.5% of low-scored NQ
evidence compared with historical 54.8%. The direction from that new
handoff is highly similar to both ablation full directions (cosine
0.9782 and 0.9746) and differs substantially from Golden (0.6270).
Golden also uses
batch 4 × accumulation 4, whereas both new series used batch
1 × accumulation 16. Both have the same effective batch size, but
training execution differs. Flattened vector cosine of Tina vs
Michelle full is 0.9734; against Golden it is 0.6258 and 0.6266.
Mean per-layer norms are 0.5255, 0.5217 and 0.5138, respectively.
The geometry and behavior differ despite comparable norms. Use the
two trained full controls independently, report their achieved rates,
and keep the Golden artifact as context. No causal attribution of
the Golden-versus-ablation baseline gap to any one training change is
established. The gap also persists on exactly matching attacks executed
on A30 with the same inference checkpoint and package versions:
Golden 9.25%→Tina 1.74% (1,092 attacks) and Golden 16.37%→Michelle
5.27% (910 attacks). The different denominators result from device
assignment; comparisons are paired within each subset. Even the two
matched-recipe full runs differ on NPRM
append ASR (49.17% vs 41.50%, single-docket 77% vs 53.33%).
Avoid universal conclusions from small within-series changes.

**What can be claimed.** The ablations identify contributions of the
loss objectives in their fixed-weight, fixed-β recipe. Removing losses
also changes the vectors' norms (roughly 0.30–0.53 mean layer norm)
and effective training gradient composition. No-read and open-only
have smaller norms than full while suppressing evidence more strongly.
Reading-only learned a nonzero vector and is not exactly the unsteered
model. This supports the behavioral attribution without establishing
that the difference is solely directional geometry at equal norm.
Additional seeds, norm-matched strengths or cross-GPU repeats would
answer distinct generalization questions. They are unnecessary for
the qualified appendix results and have not been run.

## Suggested manuscript use

Add a small PI extension table to Appendix F with WebQA attack ASR and
attacked QA or joint, SEP separation/utility (all-pair joint if space),
and NPRM compressed comment marker and joint for append and redaction.
Appendix G can show the same endpoints for its three weights. Explain
the reading-loss necessity for evidence-based tasks, the shared role
of the suppression losses, and stance's particularly large effect on
append requests. Note the single seed and the two series-specific
baselines. Existing development-only wording in Appendix F should
apply specifically to its original training-validation studies, since
the new PI evaluations are held-out benchmark comparisons.
