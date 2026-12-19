# Steerable Skepticism — ACL paper draft

Open [main.pdf](main.pdf) for the compiled paper or [main.tex](main.tex) for the source. The draft uses the ACL format and is allowed to exceed the eight-page submission limit during drafting. This is a separate, non-anonymous ACL preprint project derived from the course Overleaf report at commit 63636061e8de7863a717d7b0157f4dcf8cdea2eb. Build locally with `latexmk -pdf main.tex`, or upload the source, style files, bibliography, sections and figures to a separate Overleaf project.

## Changes to discuss with the team

This revision starts again from the course report. Its original title and core abstract wording are retained, with the BIPIA result integrated into the original evaluation sentence and a short NPRM finding connected to the discount law. The new measured contributions and targeted corrections are the focus of the changes.

| Section | Changes from the course report |
|---|---|
| Abstract and introduction | Original wording, with a short BIPIA/NPRM addition and a focused paragraph on factual credibility versus instruction authority. |
| Problem formulation, learning objective, experimental setup, discount law, related work | Original section files retained verbatim. |
| Residual discounting and training data | Original equations and wording; added compressed strength mapping. The full training-data subsections and illustrative reading example are restored to the main text. |
| Credibility QA | Corrected single-BOS numbers, added compression and mean-matched results and a short weak-evidence comparison. |
| Credibility attack benchmark | Purab's original text and results, with terminology clarified. The original full table is restored to the main section, with a reference to the compression discussion. |
| BIPIA | Original setup and main results with targeted additions for joint QA, scoring correction, and independent adaptive results. The original figure and timing comparison are restored in the main BIPIA section; the expanded numerical table and its explanation appear together in Appendix H.1. |
| NPRM and compression interpretation | The new main NPRM section emphasizes the attack-resistance and factual-preference trade-off and integrates the compression reconciliation with the credibility QA results and conclusion. The standalone reconciliation section was removed. Hierarchy + XML is the main prompt, plain is the prompt ablation. The illustrative example is in the main benchmark-design subsection. The supporting clean, steering, score, source, placement and prompt ablations are in Appendices I and J. |
| Conclusion | Original main paragraph with the integrated interpretation of the NPRM and credibility findings. Limitations are separate. |
| Appendices | Original loss-term, loss-weight and adaptive-strength-transfer sections are retained verbatim; updated SEP, GCG and cross-checkpoint comparisons. The original architecture illustration is Figure 2 in Section 3.1; the original low-scored-source illustration is Figure 1 in the Introduction. |
| Ethics and team | Ethical Considerations and AI-assistance disclosure after Limitations. Individual team contributions remain in the internal draft and are automatically omitted by the ACL review option. |

For reviewing text changes, the section filenames match the [original course report](../overleaf-final-report/6b174eff63f64338a9bd6ae7/sections). Compare any corresponding source file, or use git diff --no-index overleaf-final-report/6b174eff63f64338a9bd6ae7/sections acl-paper-draft/sections from the repository root. Some unchanged paragraphs appear as moves to the appendix.

For submission, reduce the main text to the required page limit, switch the ACL package from preprint to review, check identifying source links, and complete the Responsible NLP Research Checklist, including the writing/coding-assistance disclosure. Keep the contributions statement in this team draft.

## Source evidence

| Draft content | Repository evidence |
|---|---|
| Course method, training, persuasion, credibility attack benchmark and loss ablations | [Original course report source](../overleaf-final-report/6b174eff63f64338a9bd6ae7/main.tex) |
| Updated credibility QA, BIPIA, cross-checkpoint results and static evaluations | [Golden analysis](../docs/research/GOLDEN_RESULTS.md) and [consolidated workbook](../IRAG_Consolidated_Research_v2_2026-12-17.xlsx) |
| Full SEP, Vanilla expanded BIPIA and independently optimized adaptive GCG | [Bronze analysis](../docs/research/BRONZE_RESULTS.md) |
| Main NPRM results | [NPRM summary](../nprm/RESULTS_V2_SUMMARY.md), [full analysis](../nprm/RESULTS_V2.md), [workbook](../nprm/IRAG_NPRM_v2.xlsx) |
| NPRM plain-prompt ablation | [Plain prompt results](../nprm/RESULTS.md) |
| Compression reconciliation | [Consolidated workbook, Compression sheet](../IRAG_Consolidated_Research_v2_2026-12-17.xlsx), [Golden analysis](../docs/research/GOLDEN_RESULTS.md), NPRM and original course report Appendix C |

The underlying Golden campaign is 1796967037098905773-21e0dd. The primary NPRM campaign is 1797572616687290825-46492c (Git 1c25a533ec997dd948cb968a3183b7d43c0f8609, node 3f70998dad0e2ddade9bc530a98868c86d156895e2565232ce6a461b93166c30). See the linked reports/workbooks for complete attempt and checkpoint identities. No experiments were rerun to prepare this draft.
