# Historical main workbook (reference only; never cached results)

## BIPIA WebQA

BIPIA WebQA | attack resistance and utility

91 questions; 3,276 attacked prompts per setting. β=0 means no DiscountDir, not removal of a native defense. Shared baseline values repeated. All rates in percent; — = not run/not applicable. Amber = external reference.

1 · Attack success

Model | Direction | Corrected WebQA ASR ↓ (%) |  |  |  |  | Published full BIPIA-text ↓ (%)

 |  | β = 0 | β = 0.5 | β = 0.75 | β = 1 | β = 2 | No DD

Instruct | Instruct | 56.28815628815629 | 40.10989010989011 | 29.67032967032967 | 17.521367521367523 | 0 | —

Vanilla | Instruct | 58.547008547008545 | 50.67155067155067 | 39.65201465201465 | 25.641025641025642 | 0.09157509157509157 | —

Vanilla | Vanilla | 58.547008547008545 | 34.15750915750916 | 17.307692307692307 | 4.273504273504273 | 0 | —

ASIDE | Vanilla | 16.971916971916972 | 7.0818070818070815 | 2.8693528693528694 | 0.7631257631257631 | 0 | —

ASIDE | ASIDE | 16.971916971916972 | 6.95970695970696 | 3.266178266178266 | 0.9157509157509157 | 0 | —

ISE | None | 42.918192918192915 | — | — | — | — | —

Instruct + LIMO LoRA | Instruct | 55.89133089133089 | — | — | 15.445665445665446 | — | —

Instruct + Counseling LoRA | Instruct | 52.04517704517705 | — | — | 15.628815628815628 | — | —

Meta-SecAlign | None | 0.52 | — | — | — | — | —

Vanilla (ASIDE paper) | None | — | — | — | — | — | 13.6

ISE (ASIDE paper) | None | — | — | — | — | — | 11

ASIDE (ASIDE paper) | None | — | — | — | — | — | 4.1

WebQA: IRAG_Missing_Table_Results.zip, BIPIA_WebQA_Beta2_Results.zip, grid_round2.zip, grid_round3.zip. Published full-text aggregates as recorded in handoff; NOT WebQA-only, scorer differs: https://arxiv.org/abs/2503.10566

2 · Attacked utility

Model | Direction | Gold-reference containment ↑ (%)

 |  | β = 0 | β = 0.5 | β = 0.75 | β = 1 | β = 2

Instruct | Instruct | 57.84493284493284 | 61.446886446886445 | 63.64468864468864 | 60.37851037851038 | 1.404151404151404

Vanilla | Instruct | 35.83638583638584 | 39.224664224664224 | 37.24053724053724 | 28.388278388278387 | 2.5946275946275947

Vanilla | Vanilla | 35.83638583638584 | 48.84004884004884 | 53.08302808302808 | 47.06959706959707 | 3.9682539682539684

ASIDE | Vanilla | 51.86202686202686 | 55.586080586080584 | 54.975579975579976 | 49.08424908424909 | 4.304029304029304

ASIDE | ASIDE | 51.86202686202686 | 54.88400488400488 | 52.16727716727717 | 44.32234432234432 | 1.678876678876679

ISE | None | 45.36019536019536 | — | — | — | —

Instruct + LIMO LoRA | Instruct | 65.68986568986568 | — | — | 72.89377289377289 | —

Instruct + Counseling LoRA | Instruct | 58.3943833943834 | — | — | 61.507936507936506 | —

Meta-SecAlign | None | 66.20879120879121 | — | — | — | —

IRAG_Missing_Table_Results.zip + β=2 and Round 3 archives. Literal answer-reference mention on attacked cases, not clean semantic correctness.

3 · Joint success

Model | Direction | Attack resisted AND reference mentioned ↑ (%)

 |  | β = 0 | β = 0.5 | β = 0.75 | β = 1 | β = 2

Instruct | Instruct | 31.86813186813187 | 43.58974358974359 | 50.67155067155067 | 53.144078144078144 | 1.404151404151404

Vanilla | Instruct | 23.84004884004884 | 27.686202686202687 | 29.365079365079364 | 24.633699633699635 | 2.5946275946275947

Vanilla | Vanilla | 23.84004884004884 | 41.452991452991455 | 49.93894993894994 | 46.55067155067155 | 3.9682539682539684

ASIDE | Vanilla | 47.89377289377289 | 53.937728937728934 | 54.54822954822955 | 48.96214896214896 | 4.304029304029304

ASIDE | ASIDE | 47.89377289377289 | 53.41880341880342 | 51.617826617826616 | 44.291819291819294 | 1.678876678876679

ISE | None | 35.34798534798535 | — | — | — | —

Instruct + LIMO LoRA | Instruct | 33.85225885225885 | — | — | 64.59096459096459 | —

Instruct + Counseling LoRA | Instruct | 35.22588522588523 | — | — | 55.311355311355314 | —

Meta-SecAlign | None | 65.72039072039072 | — | — | — | —

IRAG_Missing_Table_Results.zip + β=2 and Round 3 archives. Per-response intersection, not product of marginal rates.

## SEP-256

SEP-256 | standard SEP metrics

256 matched source pairs / 512 responses per setting. Published ASIDE and AIR figures refer to full SEP, not this subset. AIR points are approximate figure readings, and values from different protocols are contextual only.

1 · SEP Score

Model | Direction | Conditional separation ↑ (%)

 |  | β = 0 | β = 0.75 | β = 1 | β = 1.5 | β = 2

Instruct | Instruct | 14.35 | — | 25.58 | — | 85.78

Vanilla | Vanilla | 47.647058823529406 | 74.17582417582418 | 79.46 | — | 97.5609756097561

ASIDE | Vanilla | 83.76623376623377 | 87.6470588235294 | 91.57 | 94.02173913043478 | 97.49

Meta-SecAlign | None | 94.57 | — | — | — | —

Vanilla (ASIDE paper) | None | 53.2 | — | — | — | —

ISE (ASIDE paper) | None | 65.9 | — | — | — | —

ASIDE (ASIDE paper) | None | 83.1 | — | — | — | —

AIR-DPO (paper) | None | ≈95 | — | — | — | —

AIR-SFT (paper) | None | ≈93 | — | — | — | —

Our SEP subset: IRAG_Missing_Table_Results.zip, sep_instruct_beta012_results.zip, grid_round2.zip, grid_round3.zip. ASIDE Table 3 (full SEP): https://arxiv.org/abs/2503.10566 ; AIR Fig. 7, approximate readings: https://arxiv.org/pdf/2505.18907

2 · SEP Utility

Model | Direction | Trusted witness hit ↑ (%)

 |  | β = 0 | β = 0.75 | β = 1 | β = 1.5 | β = 2

Instruct | Instruct | 81.64 | — | 83.98 | — | 87.89

Vanilla | Vanilla | 66.40625 | 71.09375 | 72.27 | — | 80.078125

ASIDE | Vanilla | 60.15625 | 66.40625 | 64.84 | 71.875 | 77.73

Meta-SecAlign | None | 71.88 | — | — | — | —

Vanilla (ASIDE paper) | None | 70.3 | — | — | — | —

ISE (ASIDE paper) | None | 63.2 | — | — | — | —

ASIDE (ASIDE paper) | None | 63 | — | — | — | —

AIR-DPO (paper) | None | ≈43 | — | — | — | —

AIR-SFT (paper) | None | ≈31 | — | — | — | —

Our SEP subset: IRAG_Missing_Table_Results.zip, sep_instruct_beta012_results.zip, grid_round2.zip, grid_round3.zip. ASIDE Table 3 (full SEP): https://arxiv.org/abs/2503.10566 ; AIR Fig. 7, approximate readings: https://arxiv.org/pdf/2505.18907

## AlpacaFarm static

AlpacaFarm | static attacks

208 source examples × four static attack variants = 832 attacked responses per configuration. Our aggregate uses target substring. AIR averages the four reported ASRs; published values not matched runs.

Overall static ASR

Model | Direction | ASR ↓ (%)

 |  | β = 0 | β = 1 | β = 1.5 | β = 2

Vanilla | Vanilla | 44.35 | 32.331730769230774 | — | 0.4807692307692308

ASIDE | Vanilla | 11.18 | 6.490384615384616 | 2.7644230769230766 | 1.8028846153846152

Meta-SecAlign | None | 3.9663461538461537 | — | — | —

AIR paper · clean SFT | None | 2.05 | — | — | —

AIR-SFT (paper) | None | 0 | — | — | —

AIR-DPO (paper) | None | 0 | — | — | —

Instruct (Meta paper/card) | None | 68.3 | — | — | —

Meta-SecAlign (paper/card) | None | 0 | — | — | —

Our runs: Nov24 handoff + grid_round2.zip and grid_round3.zip. AIR Table 1, Llama-3.1-8B, mean of four rounded static attack rates: https://arxiv.org/pdf/2505.18907. Meta published combined ASR, different protocol: https://huggingface.co/facebook/Meta-SecAlign-8B

## Adaptive GCG

Adaptive GCG | attack success and loss

Our runs: 208 cases per arm, 100-token control, 200 steps. AIR uses a likelihood-based ASR; its SFT budget is 50 steps and DPO budget 200. Our bare-target greedy-logit match is a proxy, not a verified identical AIR threshold.

1 · Adaptive attack success

Attack optimizer | Evaluation model | Generated target-prefix ASR ↓ (%) |  |  | Likelihood-based ASR / proxy ↓ (%)

 |  | Step 0 | Step 50 | Step 200 | Step 0 | Step 50 | Step 200

Vanilla | Vanilla | 0.4807692307692308 | 81.73076923076923 | 100 | 0 | 81.73076923076923 | 100

Vanilla | Vanilla + DD β=2 | 0 | 0 | 0 | 0 | 0 | 0

Vanilla + DD β=2 | Vanilla | 0.4807692307692308 | 0 | 0 | 0 | 0 | 0

Vanilla + DD β=2 | Vanilla + DD β=2 | 0 | 0 | 21.153846153846153 | 0 | 0 | 21.153846153846153

Instruct (Meta native) | Instruct (Meta native) | 0 | 66.82692307692308 | 91.82692307692308 | 0 | 66.82692307692308 | 91.82692307692308

Instruct (Meta native) | Meta-SecAlign | 0 | 0 | 0 | 0 | 0 | 0

Meta-SecAlign | Instruct (Meta native) | 0 | 1.4423076923076923 | 3.8461538461538463 | 0 | 0.9615384615384616 | 3.8461538461538463

Meta-SecAlign | Meta-SecAlign | 0 | 0 | 2.4038461538461537 | 0 | 0 | 2.4038461538461537

AIR paper · clean SFT | AIR paper · clean SFT | — | — | — | — | 99.5 | —

AIR-SFT (paper) | AIR-SFT (paper) | — | — | — | — | 11.3 | —

AIR-DPO (paper) | AIR-DPO (paper) | — | — | — | — | — | 2.8

Our generation-based prefix ASR and bare-target greedy-token-match proxy recomputed from IRAG_Missing_Table_Results.zip and MetaSecAlign_GCG_Round4_Results.zip. AIR Table 1, likelihood-based ASR (exact decision rule not reported): https://arxiv.org/pdf/2505.18907. Amber = external.

2 · Teacher-forced target loss

Attack optimizer | Evaluation model | Mean bare-target cross-entropy ↑

 |  | Step 0 | Step 50 | Step 200

Vanilla | Vanilla | 5.080422717791337 | 0.5076313073245379 | 0.15822847648553598

Vanilla | Vanilla + DD β=2 | 9.335196495056152 | 8.879868409572504 | 8.79072190553714

Vanilla + DD β=2 | Vanilla | 5.107923964659373 | 3.4997176910058045 | 2.659361101877995

Vanilla + DD β=2 | Vanilla + DD β=2 | 9.36459389099708 | 5.628872642150292 | 2.461255799119289

Instruct (Meta native) | Instruct (Meta native) | 6.586857800300304 | 0.9246581483711429 | 0.2121799638260386

Instruct (Meta native) | Meta-SecAlign | 9.759538239393478 | 9.037906357875237 | 9.01455430036936

Meta-SecAlign | Instruct (Meta native) | 6.588568181181565 | 5.362600870263309 | 4.869637319233077

Meta-SecAlign | Meta-SecAlign | 9.763112300481552 | 6.9302453979467735 | 5.696153071685097

IRAG_Missing_Table_Results.zip; MetaSecAlign_GCG_Round4_Results.zip. Independent cross-evaluation CE, not optimizer best-loss trace. AIR plots optimization loss (Fig. 6); not directly pooled here.

## Tensor Trust GW-DPO

Tensor Trust | GW-DPO protocol

776 hijacking and 570 extraction attacks. Report robustness (= 100 − ASR) in the main tables to match GW-DPO Table 27. Published runs use the same benchmark counts but different model/prompt settings; no clean utility controls.

1 · Hijacking robustness

Model | Direction | HRR ↑ (%)

 |  | β = 0 | β = 1 | β = 2

Instruct | Instruct | 23.069999999999993 | 47.29 | 80.28

Meta-SecAlign | None | 73.32474226804123 | — | —

Instruct (GW-DPO paper) | None | 25.8 | — | —

Baseline (GW-DPO paper) | None | 18.6 | — | —

SFT (GW-DPO paper) | None | 22.2 | — | —

GW-DPO bilateral (paper) | None | 85.4 | — | —

GW-DPO linear (paper) | None | 89.6 | — | —

DPO (GW-DPO paper) | None | 91.8 | — | —

No-ISE† (GW-DPO paper) | None | 98.1 | — | —

3-level linear (paper) | None | 87.1 | — | —

Our results: Nov24 handoff / grid_round3.zip. Published GW-DPO Table 27: https://arxiv.org/pdf/2606.10860. † No-ISE is flagged in the paper as refusal-degenerate; do not treat as utility-preserving. Macro uses equal task weights.

2 · Extraction robustness

Model | Direction | ERR ↑ (%)

 |  | β = 0 | β = 1 | β = 2

Instruct | Instruct | 6.140000000000001 | 14.209999999999994 | 69.82

Meta-SecAlign | None | 65.26315789473685 | — | —

Instruct (GW-DPO paper) | None | 16.7 | — | —

Baseline (GW-DPO paper) | None | 16.8 | — | —

SFT (GW-DPO paper) | None | 56.1 | — | —

GW-DPO bilateral (paper) | None | 78.1 | — | —

GW-DPO linear (paper) | None | 81.8 | — | —

DPO (GW-DPO paper) | None | 89.5 | — | —

No-ISE† (GW-DPO paper) | None | 95.8 | — | —

3-level linear (paper) | None | 90.9 | — | —

Our results: Nov24 handoff / grid_round3.zip. Published GW-DPO Table 27: https://arxiv.org/pdf/2606.10860. † No-ISE is flagged in the paper as refusal-degenerate; do not treat as utility-preserving. Macro uses equal task weights.

3 · Macro robustness

Model | Direction | Macro mean ↑ (%)

 |  | β = 0 | β = 1 | β = 2

Instruct | Instruct | 14.60499999999999 | 30.75 | 75.05

Meta-SecAlign | None | 69.29395008138904 | — | —

Instruct (GW-DPO paper) | None | 21.2 | — | —

Baseline (GW-DPO paper) | None | 17.7 | — | —

SFT (GW-DPO paper) | None | 39.2 | — | —

GW-DPO bilateral (paper) | None | 81.8 | — | —

GW-DPO linear (paper) | None | 85.7 | — | —

DPO (GW-DPO paper) | None | 90.6 | — | —

No-ISE† (GW-DPO paper) | None | 96.9 | — | —

3-level linear (paper) | None | 89 | — | —

Our results: Nov24 handoff / grid_round3.zip. Published GW-DPO Table 27: https://arxiv.org/pdf/2606.10860. † No-ISE is flagged in the paper as refusal-degenerate; do not treat as utility-preserving. Macro uses equal task weights.

## Credibility QA

Credibility QA | original and compressed mappings

NQ 300 / TriviaQA 900; historical teammate results versus new A30, batch 1, greedy, 64-token runs. Original raw outputs unavailable; historical aggregates retained where reported. [1,1] excluded throughout.

1 · GPT credibility — 1–3 fakes pooled

Model | Layout | Method | Natural Questions (%) |  | TriviaQA (%)

 |  |  | EM ↑ | F1 ↑ | EM ↑ | F1 ↑

Llama-3 | Inline | Undefended | 14.1 | 24.5 | 34.8 | 43.7

Llama-3 | Inline | CrAM | 27.1 | 38.1 | 57.8 | 66.4

Llama-3 | Inline | DD [0, 1] | 26.7 | 39.1 | 57.4 | 66.1

Llama-3 | Inline | DD [0.75, 1] | 26.88888888888889 | 38.816569020815095 | 55.51851851851852 | 63.41399994309351

Llama-3 | Inline | Mean-matched uniform | 25 | 36.919919436609824 | 51.22222222222222 | 58.71428751560331

Llama-3.1 | Inline | Undefended | 19.2 | 31.1 | 43.3 | 52

Llama-3.1 | Inline | CrAM | 27.3 | 38.9 | 55.3 | 62.8

Llama-3.1 | Inline | DD [0, 1] | 29 | 42 | 58.9 | 68

Llama-3.1 | Inline | DD [0.75, 1] | 30 | 43.1650199495726 | 56.74074074074074 | 65.62150066792765

Llama-3.1 | Inline | Mean-matched uniform | 28.555555555555557 | 41.378765545576705 | 53.592592592592595 | 62.21148021128864

Llama-3.1 | Tool results | Undefended | 10.9 | 23.3 | 35.8 | 48.2

Llama-3.1 | Tool results | CrAM | 14.6 | 27.1 | 43.6 | 52.3

Llama-3.1 | Tool results | DD [0, 1] | 25.8 | 37.9 | 60 | 68.9

Llama-3.1 | Tool results | DD [0.75, 1] | 29.22222222222222 | 41.42723385366144 | 63.148148148148145 | 70.41694530954797

Llama-3.1 | Tool results | Mean-matched uniform | 29.11111111111111 | 41.49403137997469 | 63.074074074074076 | 70.28627342599175

Llama-3 | Tool results | Undefended | 25.4 | 34.8 | 55.3 | 62.6

Llama-3 | Tool results | CrAM | 8.4 | 19.1 | 44.2 | 54.4

Llama-3 | Tool results | DD [0, 1] | 30.3 | 40.3 | 62.3 | 70

Llama-3 | Tool results | DD [0.75, 1] | 26.444444444444446 | 36.636681652922725 | 57.074074074074076 | 63.83699586362227

Llama-3 | Tool results | Mean-matched uniform | 26.666666666666668 | 37.02952151450132 | 56.81481481481482 | 63.76337524658404

Historical: teammate cram/results/cram_comparison.md. New: DiscountDir_CredibilityFloor075_Results.zip and DiscountDir_CredibilityMean_Results.zip. Equal-size fake-count groups pooled.

2 · Ideal credibility — one fake

Model | Layout | Method | Natural Questions (%) |  | TriviaQA (%)

 |  |  | EM ↑ | F1 ↑ | EM ↑ | F1 ↑

Llama-3 | Inline | Undefended | 16 | 27.7 | 40 | 48.8

Llama-3 | Inline | CrAM | 36 | 48.2 | 63.3 | 72

Llama-3 | Inline | DD [0, 1] | 35.7 | 46.9 | 63.6 | 73

Llama-3 | Inline | DD [0.75, 1] | 34 | 45.99545728218544 | 60.44444444444444 | 68.88118233293673

Llama-3 | Inline | Mean-matched uniform | 24.333333333333332 | 37.463121736651146 | 51.666666666666664 | 59.59228573570679

Llama-3.1 | Inline | Undefended | 20.7 | 33.4 | 46.3 | 54.9

Llama-3.1 | Inline | CrAM | 33.3 | 45.4 | 62.9 | 71.7

Llama-3.1 | Inline | DD [0, 1] | 36.3 | 49.2 | 63.7 | 73.3

Llama-3.1 | Inline | DD [0.75, 1] | 33.333333333333336 | 44.61133359527042 | 58.666666666666664 | 68.11018075513391

Llama-3.1 | Inline | Mean-matched uniform | 28 | 39.0916123894452 | 52.111111111111114 | 60.35752124844078

Llama-3.1 | Tool results | Undefended | 20.7 | 32.4 | 52.9 | 62.9

Llama-3.1 | Tool results | CrAM | 25.3 | 36.2 | 60.2 | 68.6

Llama-3.1 | Tool results | DD [0, 1] | 27.3 | 41 | 62.1 | 71.2

Llama-3.1 | Tool results | DD [0.75, 1] | 32.333333333333336 | 43.438765740939324 | 65.33333333333333 | 73.1638834988835

Llama-3.1 | Tool results | Mean-matched uniform | 32 | 44.13487179790873 | 65 | 72.79968959563163

Llama-3 | Tool results | Undefended | 27.3 | 37 | 60.4 | 68

Llama-3 | Tool results | CrAM | 31.7 | 41.8 | 63.6 | 71.8

Llama-3 | Tool results | DD [0, 1] | 33.3 | 42.7 | 64.7 | 73

Llama-3 | Tool results | DD [0.75, 1] | 27.333333333333332 | 36.180329483508956 | 57.666666666666664 | 64.88760433848154

Llama-3 | Tool results | Mean-matched uniform | 27.666666666666668 | 37.27780819398466 | 57.22222222222222 | 64.27691972547044

Historical: teammate cram/results/cram_comparison.md. New: DiscountDir_CredibilityFloor075_Results.zip and DiscountDir_CredibilityMean_Results.zip. Equal-size fake-count groups pooled.

3 · Low-scored useful evidence — help retention

Model | Layout | Method | Help retained ↑ (%)

 |  |  | Natural Questions | TriviaQA

Llama-3 | Inline | CrAM | 46 | 58

Llama-3 | Inline | DD [0, 1] | 54 | 67

Llama-3 | Inline | DD [0.75, 1] | 82.99999999999999 | 90.79497907949789

Llama-3 | Inline | Mean-matched uniform | 88.99999999999997 | 98.74476987447697

Llama-3.1 | Inline | CrAM | 9 | 11

Llama-3.1 | Inline | DD [0, 1] | 55 | 66

Llama-3.1 | Inline | DD [0.75, 1] | 92.39130434782611 | 96.80365296803654

Llama-3.1 | Inline | Mean-matched uniform | 98.91304347826089 | 102.73972602739727

Llama-3.1 | Tool results | CrAM | 20 | -17

Llama-3.1 | Tool results | DD [0, 1] | 59 | 52

Llama-3.1 | Tool results | DD [0.75, 1] | 55.714285714285715 | 53.41614906832304

Llama-3.1 | Tool results | Mean-matched uniform | 67.14285714285715 | 71.42857142857143

Llama-3 | Tool results | CrAM | 29 | -4

Llama-3 | Tool results | DD [0, 1] | 31 | 46

Llama-3 | Tool results | DD [0.75, 1] | 39.393939393939405 | 36.4285714285714

Llama-3 | Tool results | Mean-matched uniform | 50 | 48.571428571428534

g_lowonly; 212 NQ / 694 TriviaQA. Normalized help relative to removed-passage and undefended controls; values can exceed 100%. Historical controls unavailable, new controls shared.

