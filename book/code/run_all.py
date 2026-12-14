#!/usr/bin/env python3
"""Запуск полного NLP-пайплайна Части IV (корпус -> fasttext -> токены -> PCA/t-SNE)."""
from __future__ import annotations

from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent


def run(cmd: list[str]) -> None:
    print('\n$', ' '.join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--max-sentences', type=int, default=12000)
    ap.add_argument('--dim', type=int, default=100)
    ap.add_argument('--epochs', type=int, default=10)
    ap.add_argument('--bpe-vocab', type=int, default=2000)
    args = ap.parse_args()

    py = sys.executable
    run([py, str(CODE/'build_nlp_corpus.py'), '--books', 'books', '--out', 'data/nlp', '--max-sentences', str(args.max_sentences), '--seed', '42'])
    run([py, str(CODE/'train_fasttext.py'), '--input', 'data/nlp/ru.txt', '--out', 'models/fasttext/ru.model', '--dim', str(args.dim), '--epochs', str(args.epochs)])
    run([py, str(CODE/'train_fasttext.py'), '--input', 'data/nlp/rusit.txt', '--out', 'models/fasttext/rusit.model', '--dim', str(args.dim), '--epochs', str(args.epochs)])
    run([py, str(CODE/'tokenizer_analysis.py'), '--pairs', 'data/nlp/pairs.jsonl', '--out', 'reports/nlp', '--bpe-vocab', str(args.bpe_vocab)])
    run([py, str(CODE/'visualize_embeddings.py'), '--ru-model', 'models/fasttext/ru.model', '--rusit-model', 'models/fasttext/rusit.model', '--pairs', 'data/nlp/pairs.jsonl', '--out', 'reports/nlp'])
    print('\nDONE. See data/nlp, models/fasttext, reports/nlp')


if __name__ == '__main__':
    main()
