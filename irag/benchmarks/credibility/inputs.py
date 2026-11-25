"""CPU eligibility, matching old CrAM low-only definition."""
from functools import lru_cache
from irag.core import ROOT
import importlib.util,json
p=ROOT/'vendor/credibility/seplib/qa.py';s=importlib.util.spec_from_file_location('cred_qa',p);qa=importlib.util.module_from_spec(s);s.loader.exec_module(qa)
@lru_cache(maxsize=2)
def dataset(ds):return json.loads((ROOT/'vendor/credibility/cram/data'/f'{ds}_1000_bge.json').read_text())[:300 if ds=='nq' else 900]
@lru_cache(maxsize=12)
def eligible(ds,cond):
 if not cond.startswith('g_lowonly'):return list(range(len(dataset(ds))))
 return [i for i,x in enumerate(dataset(ds)) if any(qa.normalize_text(r) and qa.normalize_text(r) in qa.normalize_text(t) for t in x['reranked_dense_ctxs'][:4] for r in x['reference'])]
