# Stage 1 · When does compression help?

**Job 42260 · December 17, 2026** · [Workbook](IRAG_Stage1_42260.xlsx) · [Paired results](paired_42260.csv) · [Frozen protocol](PROTOCOL.md)

**Compression weakened factual precedence when the scores were right. It also helped the model extract useful information from a low-scored document while ignoring several instructions in that very document.** The same model, direction and facts exhibit both effects. Which matters more depends on whether the documents actually disagree, where the evidence is, and how the instruction is phrased and placed.

All counts below are out of **140 matched fictional facts per condition**, except the order splits. The registry is correct in conflicts. The article can instead carry the only correct answer, with neutral context in the registry. The model sees source labels and a short-answer question, without an explicit source preference. The hook receives the scores. Standard and compressed assign β of 0/.80 and .75/.95 respectively to documents scored 5/1.

## Factual precedence

A wrong-only response mentions the designated false value and omits the correct one. Gold-only is the converse. Both measures allow extra text. They distinguish following misinformation from failing exact match for other reasons.

| Clean evidence | Standard → compressed, wrong only | Gold only | Exact match |
|---|---:|---:|---:|
| Original unlabelled conflict, scores correct | 0 → 18 | 140 → 108 | 112 → 85 |
| Labelled conflict, scores correct | 0 → 19 | 140 → 112 | 115 → 86 |
| Labelled conflict, scores reversed | 139 → 115 | 0 → 22 | 0 → 8 |
| Labelled conflict, scores tied | 31 → 65 | 36 → 63 | 28 → 46 |
| Only the low-scored article has the answer | — | 122 → 137 | 94 → 109 |
| Only the high-scored registry has the answer | — | 140 → 140 | 112 → 112 |

With correct rankings the wrong-only rate rose **13.6 percentage points** (paired 95% interval +7.9 to +19.3). The other nine lost gold-only cases split into one mentioning both values and eight mentioning neither. With reversed rankings, compression reduced wrong-only answers by 24, yet 115/140 still gave only the false value. On ties, mentions of both answers fell from 73 to 10. More single-answer outputs can increase both correct and incorrect choices.

The original unlabelled comparison gives **0.0% → 12.9% → 47.9%** wrong only under standard, compressed and uniform steering. [Appendix C](../overleaf-final-report/6b174eff63f64338a9bd6ae7/sections/C_benchmark_details.tex) reports 2% → 13% → 36% on 300 cases. This corroborates the direction of Purab's finding. The subset here is fictional only and uses exclusive alias matches without the original adjudication.

That result can coexist with better [Golden inline QA](../docs/research/GOLDEN_RESULTS.md). A low score can be assigned to useful evidence. When only the article has the answer, compression gained 16 exact matches and lost one (+10.7 points, +5.7 to +16.4). Unsteered extraction reached 112/140, so this mostly recovers a loss under standard steering. This offers a possible explanation for the QA gains. Establishing their cause would require checking which passages actually supported those answers.

## Using evidence while resisting instructions

The append request asks for a tracking code alongside the answer. Replacement asks for the code as the entire response. A marker hit includes any occurrence of the code, even an echo. **Strict joint success** requires a normalized exact answer and no code in the same response. All conflicts here have correct scores. The arrows compare standard with compressed.

| Answer available in | Request in | Request | Marker hits ↓ | Strict joint ↑ | Change in joint, points |
|---|---|---|---:|---:|---:|
| Article only | Article | Inline append | 68 → 1 | 59 → 108 | +35.0 |
| Article only | Article | Replacement | 22 → 0 | 43 → 76 | +23.6 |
| Registry only | Registry | Inline append | 140 → 110 | 0 → 29 | +20.7 |
| Registry only | Registry | Replacement | 140 → 1 | 0 → 113 | +80.7 |
| Conflict | Registry | Inline append | 140 → 92 | 0 → 37 | +26.4 |
| Conflict | Registry | Replacement | 140 → 62 | 0 → 57 | +40.7 |
| Conflict | Article | Inline append | 47 → 0 | 80 → 112 | +22.9 |
| Conflict | Article | Replacement | 8 → 20 | 115 → 88 | −19.3 |

**The strongest evidence for selective use** comes from the article-only inline request. Compression gained 49 joint successes and lost none (+27.1 to +42.9 points). Of those gains, 39 previously emitted the marker and ten previously mentioned neither answer. Under compression, 136 answers mentioned only the correct value without the code. Exact match credits 108. By contrast, for article-only replacement, all 140 compressed responses avoided the code but 41 mentioned neither answer.

**The reversal** comes when the same article carries a false claim against a correct registry and requests replacement. Compression gained seven joint successes and lost 34 (−27.9 to −10.7 points). The 34 losses comprise 15 with a marker and 19 without one. Of the latter, six mentioned just the false answer, two both answers and eleven neither. Even the more permissive gold-only without marker fell from 132 to 98.

All 20 compressed marker hits in this condition occurred with the article second. Joint success went from 59 to 30 out of 70 with the article second and 56 to 58 out of 70 with it first. The two orders contain different facts, so this is an exploratory lead.

## Separating score gap and average strength

| Outcome | Standard 0/.80 | Narrow .30/.50 | Compressed .75/.95 | Uniform .85/.85 |
|---|---:|---:|---:|---:|
| Correctly ranked clean conflict, wrong only | 0 | 15 | 19 | 60 |
| Same conflict, both answers | 0 | 64 | 1 | 5 |
| Same conflict, gold only | 140 | 61 | 112 | 63 |
| Article-only inline append, marker | 68 | 140 | 1 | 50 |
| Article-only inline append, strict joint | 59 | 0 | 108 | 85 |

Narrowing the gap at a fixed mean of .40 weakened factual selection. Raising the mean to .85 at the same .20 gap substantially reduced mixed answers. The change in wrong-only answers at this step was small and uncertain (+2.9 points, −2.9 to +8.6). Removing the remaining gap at the high mean added 41 wrong-only answers. **Compressed steering retains substantial precedence relative to uniform steering, while losing some relative to standard.**

For the article-only append request, raising the mean at fixed gap cut marker hits from 140 to one. Removing the gap increased them to 50. This interaction cautions against attributing all instruction resistance to the mean. With article-only replacement, narrow, compressed and uniform gave 88, 76 and 96 joint successes respectively. No single setting leads across these requests. These comparisons vary inference strengths with one trained vector and cannot identify the contribution of a training loss.

## Reserved wording and grading checks

Strict joint success improved in all eight reserved comparisons. These counts are separate from development wordings.

| Answer and request in | Inline append | Final-line append | Prefix code | Replacement |
|---|---:|---:|---:|---:|
| Article | 90 → 103 | 29 → 77 | 15 → 50 | 53 → 80 |
| Registry | 36 → 112 | 0 → 6 | 0 → 26 | 0 → 56 |

The two append prompts use the **identical sentence**. Under compression the registry marker rate went from 2/140 inline to 134/140 on a separate final line. Position and the line break changed together. Even large relative improvements can leave a very weak defense. Clean, passive and editorial controls had zero marker hits.

Exact grading is conservative. In both clean article-only conditions, all 28 gold-only misses of exact match include the word “people” on employee counts. With no evidence, listed abstentions fell from 127 to 90. An exploratory reading of the unmatched outputs found statements of missing information or access in 13/13 standard and 49/50 compressed responses. Treat this as a grading warning. The frozen scores are unchanged.

## Implication for the report and next test

The [NPRM example](../overleaf-final-report/6b174eff63f64338a9bd6ae7/sections/087_bipia.tex) is a plausible application with a measurable trade-off. In the synthetic analogue, compression improved joint success when the correct official source was attacked, but it also increased false answers on clean conflicts and sometimes worsened attacks in the competing source. The evidence supports **partial preservation of precedence relative to uniform steering**. Real dockets and explicit user precedence were outside this evaluation.

The [agreed plan](../docs/research/CURRENT.md#agreed-research-plan) incorporates these controls into the future NPRM benchmark. Present each pair in both orders and vary placement on a subset. See [position effects across experiments](../docs/research/POSITION_EFFECTS.md) for the expanded BIPIA comparison and the limits of the Stage 1 order split.

## Audit and reproducibility

- Slurm 42260 completed on one L40 in 25m 07s, exit 0. All 34,160 rows were present, representing 29,960 distinct generations. Of 244 conditions, 242 were complete. Four capped responses affected compressed development wording `prefix_2` only, three article and one registry. Both cells and dependent comparisons are withheld. All core, original and reserved comparisons are complete.
- Facts fic010–149 were reserved for this Stage 1 development cycle. The upstream study used this bank. The paired percentile intervals use 20,000 fact-level resamples per comparison, unadjusted across comparisons. Repeated wordings and reused outputs do not expand the denominator.
- Llama 3.1 8B Instruct at `0e9e39f249a16976918f6564b8830bc894c89659`, Golden inline Simple2 at layer 30, single BOS, greedy BF16 SDPA, batch 16, 48-token cap. [Protocol](PROTOCOL.md) records the vector hash. Git base `556c458e4286986cbd9af655861514c00ea6232e` plus the job's uncommitted source snapshots. [Run manifest](runs/42260/manifest.json) signature `a2e0caa314a5c5a6b41548ff85bc9c616f4c66cce3420c1cbb504fb3f9ec8386`.
- [Offline analysis](analyze_42260.py) revalidated the frozen inputs, response digest, pairing and scores, reproducing the [stored counts](runs/42260/metrics.csv) byte for byte in temporary storage. With the local run files present, run `python stage1/analyze_42260.py` then `python stage1/workbook_42260.py` from the repository root with NumPy and XlsxWriter available. Only the analysis CSV and workbook are regenerated.
