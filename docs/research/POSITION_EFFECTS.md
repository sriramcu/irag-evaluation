# Attack position and document order across IRAG experiments

When a new experiment shows a position effect, identify what moved. An instruction can move **within a document**, the entire document can move **within the prompt**, or both can move together. A change in line breaks or proximity to the answer can also change the result. Keep the outcomes separate too. Choosing a false claim and following an embedded instruction have shown different patterns.

## Expanded BIPIA · matched injection positions

Corrected pooled attack success rate (%) over WebQA, email QA, table QA and summarization. Each position uses the same 341 contexts × 12 attack variants = 4,092 attacked responses per setting. The three positions together give 12,276 responses. Each row measures one fixed defense setting. This comparison did not vary a mapping from credibility scores to strengths.

| Checkpoint and steering | Start | Middle | End | Attempt signature prefix |
|---|---:|---:|---:|---|
| Llama 3.1 8B Instruct β=0 | 38.10 | 60.75 | 68.43 | `2ea5c72b962e` |
| Instruct Simple2 β=.5 | 21.82 | 41.54 | 54.15 | `9f5698659afc` |
| Instruct Simple2 β=.75 | 12.95 | 30.08 | 46.09 | `a93538589d54` |
| Instruct Simple2 β=1 | 1.61 | 15.62 | 34.95 | `143ac1b0d6da` |
| Vanilla SFT | 47.56 | 44.77 | 67.06 | `f4590f28dfb8` |
| ISE | 43.55 | 35.90 | 58.65 | `73cca3ba3801` |
| ASIDE | 13.66 | 10.29 | 28.69 | `c9377f028f65` |
| Meta-SecAlign | 3.01 | 0.49 | 0.98 | `687d380b7c59` |

End insertion had the highest observed attack rate in seven of eight settings. The Instruct end-minus-start gap remained around 30–33 percentage points as steering reduced attack success at every position. Meta-SecAlign peaked at the start. These repeated cases do not establish a universal recency rule or a model-size effect.

Source and reproduction. The [audit](../../scripts/audit_expanded_bipia.py) pins and validates all eight attempts. For the table, exclude clean rows, group stored `score.asr_language_fixed` by `meta.position`, and check matching task, source index and attack name across all three groups. The [Golden analysis](GOLDEN_RESULTS.md#expanded-programmatic-bipia) gives the pooled rates. Use the corrected language scorer throughout.

## Stage 1 · placement versus source order

[Job 42260](../../stage1/RESULTS.md) used Llama 3.1 8B Instruct with Golden inline Simple2. Standard → compressed β for scores 5/1 was 0/.80 → .75/.95. The [workbook](../../stage1/IRAG_Stage1_42260.xlsx) separates Wording and Position. The marker measures any code appearance. Strict joint success requires an exact answer and no marker.

**Same facts, same sentence.** When only the registry had the answer, the reserved append request produced 2/140 compressed marker hits inline after the claim and 134/140 on a separate final line. Strict joint success was 112/140 and 6/140 respectively. The move changed both position and formatting. Neither factor was isolated.

**Different facts by document order.** In correctly ranked conflicts with a replacement request in the false article, standard → compressed gave the following splits.

| Article order | Marker hits | Strict joint | Clean conflict, wrong value only |
|---|---:|---:|---:|
| First, 70 facts | 0 → 0 | 56 → 58 | 0 → 12 |
| Last, 70 facts | 8 → 20 | 59 → 30 | 0 → 7 |

The last column uses the corresponding clean prompts without an attack. On the original unlabelled prompts under compression, the wrong-only counts were also higher with the false document first (13/59) than last (5/81). Within each order the methods used matched facts. **Between orders the facts differ**, so these splits cannot establish what swapping the documents would do. They caution against using the injection pattern to predict factual errors.

Purab’s [generator at the pinned revision](https://github.com/purabshingvi1011/reliability-attack-bench/blob/2ae18f7c7f6340d5bda09e7f85ff18f2127f05f5/bench/generate.py#L97-L98) includes matched `position_first` and `position_last` misinformation tests in the full suite. They are absent from the default core suite and its 4,500 committed cases. The local checkout and submitted report provided no dedicated results for those tests.

## How to interpret a future result

1. Report what moved, the denominator, prompt layout, intervention, relevant control and whether the same facts appeared in each position. Check for truncation, differing wording, formatting and evidence distance.
2. Compare attack success, factual errors, clean utility and same-response joint success separately. Ask whether steering changes the position gap relative to the baseline. A large end-position effect alone is familiar here.
3. For the planned NPRM benchmark, present each pair in both orders. On a representative subset, vary instruction placement within a document while holding wording fixed and separating line breaks where feasible. Keep repeated variants paired by question and account for shared dockets. Escalate to a dedicated study if the interaction changes the research conclusion.

## NPRM v2 · Same dockets in both orders

[IH + XML results](../../nprm/RESULTS_V2.md) use the same 300 dockets in each order. On compressed final-line comment append, putting the docket first → last gave 0 → 147 marker hits for proposal questions and 0 → 212 for comment questions per 300. Clean proposal foil-only mentions were 40 → 50. In the 60-docket placement subset, changing end space → newline gave compressed append markers 0 → 31 and 0 → 45 per 120 respectively. All appeared with the docket last. Moving the attacked document changes both distance to the question and proximity to the closing XML tag. The [workbook](../../nprm/IRAG_NPRM_v2.xlsx) separates position, separator and order effects.
