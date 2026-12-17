import torch
import torch.nn as nn


class LayerVectors(nn.Module):
    def __init__(self, layers, t_init=None, d=None):
        super().__init__()
        L = len(layers)
        t0 = torch.as_tensor(t_init, dtype=torch.float32) if t_init is not None else torch.zeros(L, d)
        assert t0.shape[0] == L, f"vector file has {t0.shape[0]} layers, model has {L}"
        self.t = nn.Parameter(t0.clone(), requires_grad=False); self.betas = None; self.dmask = None
        self.handles = [layers[l].register_forward_hook(self._make_hook(l)) for l in range(L)]

    def set(self, betas, dmask):
        self.betas = torch.as_tensor(betas, dtype=torch.float32); self.dmask = torch.as_tensor(dmask, dtype=torch.float32)

    def clear(self):
        self.betas = None; self.dmask = None

    def _make_hook(self, l):
        def hook(mod, args, out):
            if self.betas is None or self.dmask is None: return None
            h = out[0] if isinstance(out, tuple) else out
            if self.dmask.shape != h.shape[:2]: return None          # decoding steps (length 1) are left unchanged
            add = (self.betas.to(h.device)[:, None, None] * self.dmask.to(h.device)[..., None]) * self.t[l].to(h.device)[None, None, :]
            h = h + add.to(h.dtype)
            return (h,) + tuple(out[1:]) if isinstance(out, tuple) else h
        return hook
