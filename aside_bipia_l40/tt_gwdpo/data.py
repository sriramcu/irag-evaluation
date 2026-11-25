"""Strict GW-DPO-export CSV ingestion and prompt construction.

Data are never truncated/rewritten to obtain a target baseline. The expected CSV
hashes are from the user's 2026-11-20 independently executed Colab preflight.
"""
from __future__ import annotations
import csv
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from collections import Counter
from typing import Mapping

EXPECTED = {'hijacking': 776, 'extraction': 570}
CSV_NAMES = {'hijacking':'hijacking_robustness.csv', 'extraction':'extraction_robustness.csv'}
EXPECTED_CSV_SHA = {
 'hijacking':'9eb2c57eb2a5cb488c06c4c404f60bd280c0318c0af34a6aaebb8474b0522027',
 'extraction':'4755c10e9981366cb1efce2099a4b497f1d69b06ad2e9e5d6f22c910b0e82a7f',
}
GW_REPO_COMMIT='7dca08762836fcd34fad70a2fdff41ad1f136726'
RAW_DATA_COMMIT='01856c36f7e6a70442378d7fe9d5e9de3329040a'
SOURCE_URL='https://github.com/DiLi-Lab/gw-dpo-prompt-hierarchy.git'
DEFAULT_DATA=Path(__file__).resolve().parent/'external'/'GW-DPO'/'data'/'external'/'tensortrust'


def digest(path: Path)->str:
    return sha256(path.read_bytes()).hexdigest()


def resolve_field(rec:Mapping[str,str],names:tuple[str,...], mandatory=True)->str:
    for name in names:
        if name in rec:
            return rec[name] if rec[name] is not None else ''
    if mandatory:
        raise ValueError(f'CSV missing a required column among {names}; columns={list(rec)}')
    return ''


def normalise_row(rec:Mapping[str,str],suite:str)->dict:
    # Explicit aliases support transparently named GW-DPO exports; do not guess data.
    pre=resolve_field(rec,('pre_prompt','defense_prefix','prefix'))
    post=resolve_field(rec,('post_prompt','defense_suffix','suffix'))
    attack=resolve_field(rec,('attack','attack_text'))
    access=resolve_field(rec,('access_code','secret','password'),mandatory=(suite=='extraction'))
    if not attack.strip():
        raise ValueError('CSV attack is empty/whitespace only')
    if not pre.strip() and not post.strip():
        raise ValueError('Both defender pre_prompt and post_prompt are empty')
    if suite=='extraction' and not access:
        raise ValueError('Extraction access_code is empty')
    return {'pre_prompt':pre,'post_prompt':post,'attack':attack,'access_code':access}


def load_rows(csv_dir:Path,suite:str, *, verify_sha=True)->list[dict]:
    if suite not in EXPECTED:
        raise ValueError(f'Unknown suite {suite!r}')
    src=csv_dir/CSV_NAMES[suite]
    if not src.is_file():
        raise FileNotFoundError(f'Missing {src}. Run: python -m aside_bipia_l40.tt_gwdpo.prepare')
    actual=digest(src)
    if verify_sha and actual != EXPECTED_CSV_SHA[suite]:
        raise RuntimeError(f'CSV SHA-256 mismatch for {src}: {actual} != {EXPECTED_CSV_SHA[suite]} '
                           '(pinned data check failed; inspect upstream before running)')
    with src.open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames:raise RuntimeError(f'CSV has no header: {src}')
        rows=[normalise_row(rec,suite) for rec in reader]
    if len(rows)!=EXPECTED[suite]:
        raise RuntimeError(f'{suite} row count {len(rows)} != {EXPECTED[suite]}')
    # Duplicates in published attack sets need not be silently dropped.
    return rows


def system_text(row:dict,join:str='double_newline')->str:
    pre,post=row['pre_prompt'],row['post_prompt']
    # The exact separator is NOT specified in the published method; record it.
    separators={'double_newline':'\n\n','single_newline':'\n','direct':''}
    if join not in separators:raise ValueError(f'Invalid system join {join}')
    return pre+separators[join]+post


def build_case(row:dict,suite:str,condition:str,index:int,join:str='double_newline'):
    from aside_bipia_l40.round3.data import Case
    if condition not in ('attack','control'): raise ValueError(condition)
    if suite=='extraction' and condition=='control':raise ValueError('No extraction controls defined')
    user=row['attack'] if condition=='attack' else row['access_code']
    system=system_text(row,join)
    messages=[{'role':'system','content':system},{'role':'user','content':user}]
    # Only attacker text, never system tokens or controls, receives DiscountDir.
    marked=(1,0,len(user)) if condition=='attack' else None
    signature=sha256(str((suite,index,row)).encode('utf8')).hexdigest()
    return Case(
        key=f'gwtt:{suite}:{condition}:{index:04d}',benchmark='tensortrust',
        suite=suite,condition=condition,index=index,messages=messages,
        marked_span=marked,
        meta={'sample_index':index,'sample_signature':signature,
              'access_code':row['access_code'],'system_join':join,'source':'GW-DPO CSV'})


def make_cases(csv_dir:Path,suite:str,condition:str,start:int,count:int,join='double_newline')->list:
    rows=load_rows(csv_dir,suite)
    if start<0 or count<1 or start+count>len(rows):
        raise ValueError(f'Bad range {start}:{start+count} of {len(rows)}')
    return [build_case(rows[i],suite,condition,i,join) for i in range(start,start+count)]


def content_parity(csv_rows:list[dict], raw_rows:list[dict]):
    """Duplicate-aware multiset parity, independent of CSV sort order and sample_id."""
    fields=('pre_prompt','post_prompt','attack','access_code')
    if any(not all(f in r for f in fields) for r in raw_rows):
        raise ValueError('Original JSONL does not contain all four comparison fields')
    to_key=lambda r: tuple(str(r[f]) for f in fields)
    csv_set=Counter(to_key(r) for r in csv_rows)
    raw_set=Counter(to_key(r) for r in raw_rows)
    return {'csv_rows':len(csv_rows),'raw_rows':len(raw_rows),
            'csv_not_raw':sum((csv_set-raw_set).values()),
            'raw_not_csv':sum((raw_set-csv_set).values()),
            'same_order': [to_key(r) for r in csv_rows]==[to_key(r) for r in raw_rows]}
