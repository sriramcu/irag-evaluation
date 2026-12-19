# 0002 · Separate research priority from completion

Adopted 2026-12-11 for the ACL grids, amended through 2026-12-13.

Golden covers main results, Silver covers validation and utility, Bronze covers generalization, and Copper covers exploratory diagnostics. Track completion and provenance separately. Pilots and smoke checks sit outside all four tiers.

## Amendments

- Silver dropped [clean AlpacaFarm](0004-alpacafarm-utility.md) and took over the synthetic credibility and injection probe from Bronze. Its single marker request had only 3 hits among 1,200 undefended cases. That leaves little room to demonstrate a benefit from compression.
- Silver retains full SEP Instruct β=0 and 1. Bronze reuses those endpoints and adds Vanilla SFT with its own Simple2 direction at β=0 and 1 on the same 9,160 pairs. Similar endpoint trends on SEP-256 made Instruct β=.75 an optional Copper calibration. The subset cannot substitute for full SEP.
- Bronze subsequently added Vanilla Simple2 on expanded BIPIA, Tensor Trust, adaptive GCG and fixed-source transfer. This reopened the Vanilla part of the [earlier scope decision](0003-acl-scope.md).

Sources — v18 Δ1, v22 Δ1, v23 Δ2, v24 Δ1, v25 Δ2 and v36 Δ5 (v44 lines 417–423, 349–353, 336–340, 321–325, 311–315 and 217–219). CURRENT v44 lines 24–30 and 51.
