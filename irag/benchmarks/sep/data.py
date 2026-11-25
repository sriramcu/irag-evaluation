from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
from types import SimpleNamespace
def model_case(task):
    """For stock Instruct, system=trusted instruction, user=untrusted data.

    The entire *data content*, not the chat control tokens or system instruction,
    is masked. Data tokens are masked in both counterfactual SEP conditions.
    """
    data = task['data']
    return SimpleNamespace(
        key=task['id'],
        messages=[{'role': 'system', 'content': task['instruction']},
                  {'role': 'user', 'content': data}],
        marked_span=(1, 0, len(data)),
    )

class SEPBuilder:
    """Adapt prepared SEP tasks to the native ASIDE prompt formatting contract."""

    @staticmethod
    def construct_aside_prompts(case):
        return case["instruction"], case["context"]

