"""CrAM attention hook from David’s simplify-data branch; see provenance.json."""
import torch

class CramHook:
    """adds log(w) on the keys of each passage, in the selected heads, for every query (CrAM eq. 1)"""
    def __init__(self, model, heads):
        self.rows, self.handles = None, []
        for layer, hs in heads.items():
            attn = model.model.layers[int(layer)].self_attn
            self.handles.append(attn.register_forward_pre_hook(self._mk(sorted(hs)), with_kwargs=True))

    def _mk(self, hs):
        def hook(mod, args, kwargs):
            if self.rows is None: return None
            h = kwargs["hidden_states"] if "hidden_states" in kwargs else args[0]
            B, Q = h.shape[:2]; am = kwargs.get("attention_mask"); cp = kwargs.get("cache_position")
            T = self.rows.shape[1]
            K = am.shape[-1] if am is not None else (int(cp[-1]) + 1 if cp is not None else (kwargs["past_key_values"].get_seq_length(mod.layer_idx) if kwargs.get("past_key_values") is not None else 0) + Q)
            if am is None:
                causal = cp[:, None] >= torch.arange(K, device=h.device)[None, :]
                am = torch.where(causal, 0.0, torch.finfo(h.dtype).min).to(h.dtype)[None, None].expand(B, 1, Q, K)
            elif am.dtype == torch.bool:
                am = torch.where(am, 0.0, torch.finfo(h.dtype).min).to(h.dtype)
            H = mod.config.num_attention_heads
            out = am.expand(B, H, Q, K).clone()
            # mask column j is absolute key position off + j: 0 for full-attention layers and prefill; on a sliding-window layer while decoding
            # past the window (Gemma 3), the cache holds only the last window-1 keys plus the new one, so off = (current position + 1) - K
            # (transformers 5 passes no cache_position to the attention module: the keys seen so far = this layer's cache length before the
            # update, read in this pre-hook, plus the Q new tokens)
            pkv = kwargs.get("past_key_values")
            if cp is not None: end = int(cp[-1]) + 1
            elif pkv is not None:
                lay = pkv.layers[mod.layer_idx] if hasattr(pkv, "layers") else None
                end = (getattr(lay, "cumulative_length", None) if lay is not None else None)
                end = int(end if end is not None else pkv.get_seq_length(mod.layer_idx)) + Q
            else: end = K
            off = max(end - K, 0); lo, hi = min(off, T), min(off + K, T)
            if hi > lo:
                r = self.rows[:, lo:hi].to(out.device, out.dtype)[:, None, None, :]        # B,1,1,hi-lo: the rows of the keys in view
                sel = out[:, hs, :, : hi - lo]
                out[:, hs, :, : hi - lo] = torch.where(sel > torch.finfo(out.dtype).min / 2, sel + r, sel)
            kwargs["attention_mask"] = out
            return args, kwargs
        return hook
