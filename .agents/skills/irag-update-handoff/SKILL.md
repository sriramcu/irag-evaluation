---
name: irag-update-handoff
description: Update IRAG research continuity after substantive completed work or explicit handoff request, retaining prior deltas verbatim and refreshing the short active memo and heading index. Not for routine tasks without new research state.
---

1. Read CURRENT.md, then find relevant existing subsections: `python scripts/handoff_context.py find TOPIC` and bounded `read START END`. Do not print/read the entire long handoff into model context. Inspect actual source/report/artifacts for new facts.
2. Locate the single active `docs/research/IRAG_Research_Context_Handoff_Delta_*_v*.md`. Create the next version using scripted byte-preserving insertion immediately before the first historical Delta heading (after original header/instruction block). Rename with `git mv` or equivalent (one active handoff only). Include dated latest operative status, new findings, settings, metrics/counts, campaign/Git/provenance, caveats, decisions, and next tasks. No old sections removed or rewritten. If superseding an incorrect fact, explain in the new delta. Use code to assert removing the inserted bytes recovers the prior version exactly.
3. Refresh CURRENT.md (short startup state, not the entire history). Rebuild `python scripts/handoff_context.py build`; run `python scripts/handoff_context.py check` and sample a targeted range. Commit updated history/index together if user requests. Do not generate new experiment runs merely to update documentation.
