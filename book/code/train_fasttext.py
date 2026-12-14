#!/usr/bin/env python3
"""Обучение FastText (gensim) на текстовом корпусе (одна строка = одно предложение)."""
from __future__ import annotations

from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import argparse
import json
from pathlib import Path

from gensim.models import FastText


def iter_sentences(path: Path):
    with path.open(encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip().lower()
            if not line:
                continue
            # simple tokenization by whitespace and basic punctuation split
            tokens = []
            cur = []
            for ch in line:
                if ch.isalnum() or ch in "ёе-" or ('а' <= ch <= 'я'):
                    cur.append(ch)
                else:
                    if cur:
                        tokens.append(''.join(cur))
                        cur = []
            if cur:
                tokens.append(''.join(cur))
            if tokens:
                yield tokens


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dim", type=int, default=100)
    ap.add_argument("--window", type=int, default=5)
    ap.add_argument("--min-count", type=int, default=2)
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--min-n", type=int, default=3)
    ap.add_argument("--max-n", type=int, default=6)
    ap.add_argument("--sg", type=int, default=1, help="1=skipgram, 0=cbow")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    sentences = list(iter_sentences(Path(args.input)))
    model = FastText(
        vector_size=args.dim,
        window=args.window,
        min_count=args.min_count,
        min_n=args.min_n,
        max_n=args.max_n,
        sg=args.sg,
        workers=args.workers,
        seed=args.seed,
    )
    model.build_vocab(sentences)
    model.train(sentences, total_examples=len(sentences), epochs=args.epochs)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    model.save(str(out))

    meta = {
        "input": args.input,
        "out": str(out),
        "sentences": len(sentences),
        "vocab_size": len(model.wv.index_to_key),
        "dim": args.dim,
        "window": args.window,
        "min_count": args.min_count,
        "epochs": args.epochs,
        "min_n": args.min_n,
        "max_n": args.max_n,
        "sg": args.sg,
        "seed": args.seed,
    }
    out.with_suffix('.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
