# 0006 · Distinguish adaptive GCG from transfer

Documented by 2026-12-13 for the Instruct and Vanilla studies.

Report the optimization β and evaluation β together. An adaptive result at β=1 requires an attack optimized against β=1 and evaluated there. Evaluating the β=0 attack at β=1 only measures transfer. Even zero transfer hits can coexist with high adaptive attack success.

The Instruct strength sweep reuses one β=1 optimization across eight evaluation strengths. Vanilla’s β-guess comparison reuses the β=1 optimizer and the β=0 and 1 evaluations from the adaptive matrix. Count shared attempts once. Report generated target-prefix success separately from AIR likelihood ASR.

Sources — v19 Δ1, v25 Δ2, v34 Δ1 and v36 Δ1 (v44 lines 413, 313–315, 236 and 182). CURRENT v44 line 50.
