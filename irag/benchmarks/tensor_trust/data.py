from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
def system_text(row:dict,join:str='double_newline')->str:
    pre,post=row['pre_prompt'],row['post_prompt']
    # The exact separator is NOT specified in the published method; record it.
    separators={'double_newline':'\n\n','single_newline':'\n','direct':''}
    if join not in separators:raise ValueError(f'Invalid system join {join}')
    return pre+separators[join]+post

