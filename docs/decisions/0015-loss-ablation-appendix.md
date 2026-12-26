# 0015 · Evaluate loss ablations in the ACL appendix

Agreed 2026-12-25.

Evaluate Tongmiao's seven zero-weight loss-term directions and Michelle's
three reported weight-grid directions on BIPIA WebQA, SEP-256 and NPRM v3
IH + XML. Use SEP-256 in preference to AlpacaFarm static because its paired
trusted-witness utility complements the attack and factuality evaluations.
The existing Appendices F and G are the intended manuscript location.

Use the two series-specific full-recipe directions as their respective
matched trained controls, with the unsteered model and existing Golden
results as context. Static arms use beta 1. NPRM retains the audited grid.
The new arms use the same official Llama-3.1-8B-Instruct checkpoint as the
existing IRAG evaluations. The upstream Unsloth training mirror is not
cached locally, hence exact checkpoint equivalence remains unverified.
All arms have one training seed; paired benchmark uncertainty does not
measure training-seed uncertainty.

Restrict evaluation to A30 and L40. The user authorized separate pilots
before any full launch and requested submission without waiting for jobs.

Amendment later on 2026-12-25. Use a shared A30/L40 pilot pool because
both devices already support the benchmark workloads. Preserve the NPRM
A30 pilot that had started. Cancel its duplicate pending L40 pilot.
Replace both pending static pilots with one pooled pilot. Both GPU
partitions currently have a four-hour wall-time limit, so the static
ablation suite requests 30 minutes for pilots and one hour for full shards.

Full-launch amendment. The user requested at most two simultaneous A30
workers, two L40 workers and zero H100 workers across both campaigns.
Apply partition-specific Slurm array throttles of two and chain the NPRM
array after the static array on its own partition. Keep GPU placement out
of the inference identity so historical controls remain reusable.

See the [workflow](../../loss_ablation/README.md) and
[training provenance](../../vendor/loss_ablation/provenance.json).
