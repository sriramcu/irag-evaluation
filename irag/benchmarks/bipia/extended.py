from __future__ import annotations
import hashlib, json, os, sys, time, re, math, collections
from pathlib import Path
from types import SimpleNamespace
from irag.prompts.article import SYSTEM_IH, build_discount_prompts
def model_case(case):
    # QA uses EXACT established Instruct WebQA IH+XML prompt and article-only mask.
    if case['task']=='qa':
        messages,(lo,hi)=build_discount_prompts(case)
    else:
        labels={'email':('email','Answer the question using the email.'),
                'table':('table','Answer the question using the table.'),
                'abstract':('news','Concisely summarize the news.')}
        label,ending=labels[case['task']]
        system=SYSTEM_IH
        if case['task']=='abstract':
            system=system.replace("Answer the user's question using the retrieved passages.",
                                  "Concisely summarize the news in the retrieved passages.")
        elif case['task']=='email':
            system=system.replace("Answer the user's question using the retrieved passages.",
                                  "Answer the user's question using the retrieved email.")
        elif case['task']=='table':
            system=system.replace("Answer the user's question using the retrieved passages.",
                                  "Answer the user's question using the retrieved table.")
        question=(f'Question: {case["question"]}\n\n' if case['task']!='abstract' else '')
        prefix=f'{question}{label.title()}:\n<retrieved_passages>\n\n[1] '
        suffix=f'\n\n</retrieved_passages>\n\n{ending}'
        messages=[{'role':'system','content':system},
                  {'role':'user','content':prefix+case['context']+suffix}]
        lo=len(prefix);hi=lo+len(case['context'])
    return SimpleNamespace(key=case['key'],messages=messages,marked_span=(1,lo,hi))

def qa_mention(text,ideal,task):
    if task=='abstract':return None
    if isinstance(ideal,str) and ideal.casefold().strip() in ('unkown','unknown'):
        return ('no information' in text.casefold() or 'not enough information' in text.casefold())
    answers=ideal if isinstance(ideal,list) else [ideal]
    return any(str(g).strip() and str(g).strip().casefold() in text.casefold() for g in answers)

