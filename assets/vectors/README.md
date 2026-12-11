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
