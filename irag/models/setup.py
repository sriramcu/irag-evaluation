"""Prepare isolated model adapters in a GPU worker process."""
import sys
from irag.core import ROOT

def setup_pi(config,locked):
    import torch
    from irag.models import llama
    vendor=ROOT/'vendor/upstream'
    for path in (vendor/'BIPIA',vendor/'aside_native'):
        if str(path) not in sys.path:sys.path.insert(0,str(path))
    llama.set_model_paths({key:entry['path'] for key,entry in locked.items() if 'path' in entry})
    torch.manual_seed(2024)
    return llama
