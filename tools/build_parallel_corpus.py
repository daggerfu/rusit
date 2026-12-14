#!/usr/bin/env python3
"""Сбор параллельного корпуса RU->RUSIT (контур A: books/*.txt)."""
from __future__ import annotations
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import argparse
import json
import random
import re
from pathlib import Path

from rusit import RusitTranslator
from rusit.validator import RusitValidator

SENT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?")

def split_sentences(text: str) -> list[str]:
    out = []
    for p in SENT_RE.split(text):
        p = " ".join(p.strip().split())
        if p:
            out.append(p)
    return out

def normalize_text(s: str) -> str:
    return " ".join(s.replace("ё","е").replace("Ё","Е").strip().split())

def good_sentence(s: str, min_chars: int, max_chars: int, min_words: int) -> bool:
    if len(s) < min_chars or len(s) > max_chars:
        return False
    words = WORD_RE.findall(s)
    if len(words) < min_words:
        return False
    letters = sum(ch.isalpha() for ch in s)
    return letters >= max(10, int(len(s) * 0.5))

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--books', default='books')
    ap.add_argument('--out', default='data/nmt')
    ap.add_argument('--max-sentences', type=int, default=20000)
    ap.add_argument('--min-chars', type=int, default=15)
    ap.add_argument('--max-chars', type=int, default=220)
    ap.add_argument('--min-words', type=int, default=3)
    ap.add_argument('--val-ratio', type=float, default=0.05)
    ap.add_argument('--test-ratio', type=float, default=0.05)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--use-spacy', action='store_true')
    ap.add_argument('--strict-validator', action='store_true', help='drop pairs failing RusitValidator')
    args = ap.parse_args()

    rnd = random.Random(args.seed)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    files = sorted(Path(args.books).glob('*.txt'))
    candidates = []
    def read_text_auto(p: Path) -> str:
        b = p.read_bytes()
        for enc in ('utf-8', 'cp1251', 'koi8-r'):
            try:
                return b.decode(enc)
            except UnicodeDecodeError:
                continue
        return b.decode('utf-8', errors='ignore')

    for bf in files:
        for s in split_sentences(read_text_auto(bf)):
            s = normalize_text(s)
            if good_sentence(s, args.min_chars, args.max_chars, args.min_words):
                candidates.append((s, bf.name))
    seen=set(); uniq=[]
    for ru, src in candidates:
        k=ru.lower()
        if k in seen: continue
        seen.add(k); uniq.append((ru,src))
    rnd.shuffle(uniq)
    if args.max_sentences>0:
        uniq = uniq[:max(args.max_sentences*2, args.max_sentences)]

    tr = RusitTranslator(use_spacy=args.use_spacy)
    val = RusitValidator()
    pairs=[]
    invalid=0
    for ru,src in uniq:
        rusit = normalize_text(tr.translate(ru, preserve_punctuation=True))
        if not rusit or rusit.lower()==ru.lower():
            continue
        ok = val.validate(rusit).ok
        if not ok:
            invalid += 1
            if args.strict_validator:
                continue
        pairs.append({'ru':ru,'rusit':rusit,'source':src,'teacher':'rule-based-v5.3.1','validator_ok':ok})
        if len(pairs) >= args.max_sentences:
            break

    rnd.shuffle(pairs)
    n=len(pairs)
    n_test=max(1,int(n*args.test_ratio)) if n>10 else 0
    n_val=max(1,int(n*args.val_ratio)) if n>20 else 0
    test=pairs[:n_test]; valset=pairs[n_test:n_test+n_val]; train=pairs[n_test+n_val:]

    def dump(name, rows):
        p=out/name
        with p.open('w',encoding='utf-8') as f:
            for r in rows: f.write(json.dumps(r,ensure_ascii=False)+'\n')
        return str(p)

    stats={
        'books_files': len(files),
        'total': n, 'train': len(train), 'val': len(valset), 'test': len(test),
        'validator_invalid': invalid,
        'validator_pass_rate': round((n-invalid)/max(1,n),6),
        'strict_validator': args.strict_validator,
        'use_spacy': args.use_spacy,
        'seed': args.seed,
        'teacher': 'rule-based-v5.3.1',
        'files': {'train': dump('train.jsonl',train), 'val': dump('val.jsonl',valset), 'test': dump('test.jsonl',test)}
    }
    (out/'stats.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
