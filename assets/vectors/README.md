# Direction vectors

Vectors are selected by the keys in `configs/directions.yaml`; their file hashes are also pinned in `configs/assets.json`. Keep each trained artifact under a distinct direction ID. Do not replace an existing vector to register a new reproduction or checkpoint.

## Sriram Simple2 reproduction and ASIDE training run

Three independently trained vectors are available for future IRAG experiments:

| Direction ID | Model key | Vector file | Training layout |
| --- | --- | --- | --- |
| `llama31-inline-simple2-sriram-repro` | `instruct` | `llama31-inline-simple2-sriram-repro.pt` | Llama-3.1-8B-Instruct, inline |
| `vanilla-simple2-sriram-seed0` | `vanilla` | `vanilla-simple2-sriram-seed0.pt` | Vanilla SFT checkpoint, native ASIDE prompt format |
| `aside-simple2-sriram-seed0` | `aside` | `aside-simple2-sriram-seed0.pt` | Released ASIDE checkpoint, native ASIDE prompt format |

In an experiment YAML, set `direction` to the ID above and `model` to its listed model key. Existing runs and configs using `llama31-inline-simple2` or `aside` retain their original vectors and identities. Training provenance, exact hashes, recipe, and the Instruct similarity audit are in [`docs/research/CURRENT.md`](../../docs/research/CURRENT.md) and the active research handoff.

## David's Qwen and Gemma Simple2 directions

The cross-family experiments use David's `simplify-data` commit
`f021140085bd0120bcfffb2efa268f44c3c422e4`, AMD job 627295, both step 644.

| Direction ID | Model key | Shape | Training layout |
| --- | --- | --- | --- |
| `qwen3_8b-inline-simple2` | `qwen3_8b` | 36 × 4096 | Inline, thinking disabled |
| `gemma3_4b-inline-simple2` | `gemma3_4b` | 34 × 2560 | Inline, converted text checkpoint |

Qwen uses the training revision `b968826d9c46dd6066d109eabc6255188de91218`.
Gemma uses a verified text-only conversion of the available source revision
`093f9f388b31de276ce2de164bdc2081324b9767`; David confirmed this was the source
revision used for his training checkpoint (v51). The stored `t` tensor
is Gemma's effective direction (`u * scale`), so no additional scaling is applied.
The configuration, training logs, scale, source paths and checksums are in
[`vendor/cross_family/provenance.json`](../../vendor/cross_family/provenance.json).

## Llama-3.1 loss ablations

The seven `simple2-ablation-rt-*` directions are Tongmiao's seed-0 weight-zero
arms from `ablation-row-types`. The three `simple2-ablation-a3-*` directions
are Michelle's full recipe and selected reweightings from
`ablation-3-loss-weights`. All are final-step 644 vectors for inline Instruct.
Use each series' own full recipe as its matched baseline.

[Training provenance and exact hashes](../../vendor/loss_ablation/provenance.json)
and the [evaluation workflow](../../loss_ablation/README.md) record their
training and evaluation checkpoints, schedules, and separate direction IDs.
