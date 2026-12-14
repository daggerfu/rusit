#!/usr/bin/env python3
"""Анализ токенизации RU/RUSIT: словные токены + BPE (tokenizers)."""
from __future__ import annotations

from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from tokenizers import Tokenizer, models, pre_tokenizers, trainers

WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?|\d+|[^\s\w-]", re.UNICODE)
RUSIT_PARTICLES = {"не","был","буд","кон","ста","ся","би","ли","уже","ещё","еще","да","вы","по"}


def word_tokens(text: str) -> list[str]:
    return [m.group(0).lower().replace('ё','е') for m in WORD_RE.finditer(text)]


def analyze_words(texts: list[str], name: str) -> dict:
    counter = Counter()
    total = 0
    lengths = []
    for t in texts:
        toks = [x for x in word_tokens(t) if x.strip()]
        counter.update(toks)
        total += len(toks)
        lengths.extend(len(x) for x in toks)
    types = len(counter)
    top = counter.most_common(30)
    particle_counts = {p: counter.get(p, 0) for p in sorted(RUSIT_PARTICLES) if counter.get(p, 0) > 0}
    return {
        "name": name,
        "texts": len(texts),
        "tokens": total,
        "types": types,
        "type_token_ratio": round(types / max(1, total), 6),
        "avg_token_len": round(sum(lengths) / max(1, len(lengths)), 4),
        "top30": top,
        "particle_counts": particle_counts,
    }


def train_bpe(text_file: Path, vocab_size: int = 8000) -> Tokenizer:
    tokenizer = Tokenizer(models.BPE(unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    trainer = trainers.BpeTrainer(vocab_size=vocab_size, special_tokens=["[UNK]", "[PAD]", "[BOS]", "[EOS]"])
    tokenizer.train([str(text_file)], trainer)
    return tokenizer


def analyze_bpe(texts: list[str], tokenizer: Tokenizer, name: str) -> dict:
    total_words = 0
    total_bpe = 0
    whole_word = 0
    bpe_lens = []
    sample = []
    for t in texts:
        words = [w for w in re.findall(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?", t.lower().replace('ё','е'))]
        for w in words:
            enc = tokenizer.encode(w)
            n = len(enc.tokens)
            total_words += 1
            total_bpe += n
            bpe_lens.extend(len(tok) for tok in enc.tokens)
            if n == 1:
                whole_word += 1
            if len(sample) < 30:
                sample.append({"word": w, "bpe": enc.tokens})
    return {
        "name": name,
        "vocab_size": tokenizer.get_vocab_size(),
        "words": total_words,
        "bpe_tokens": total_bpe,
        "fertility_tokens_per_word": round(total_bpe / max(1, total_words), 6),
        "whole_word_rate": round(whole_word / max(1, total_words), 6),
        "avg_bpe_token_len": round(sum(bpe_lens) / max(1, len(bpe_lens)), 4),
        "sample": sample,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--out", default="reports/nlp")
    ap.add_argument("--bpe-vocab", type=int, default=2000)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pairs = [json.loads(line) for line in Path(args.pairs).read_text(encoding='utf-8').splitlines() if line.strip()]
    ru_texts = [p['ru'] for p in pairs]
    rusit_texts = [p['rusit'] for p in pairs]

    # save plain texts for BPE training
    ru_file = out / 'ru_corpus.txt'
    rusit_file = out / 'rusit_corpus.txt'
    ru_file.write_text('\n'.join(ru_texts), encoding='utf-8')
    rusit_file.write_text('\n'.join(rusit_texts), encoding='utf-8')

    word_ru = analyze_words(ru_texts, 'ru')
    word_rusit = analyze_words(rusit_texts, 'rusit')

    bpe_ru = train_bpe(ru_file, vocab_size=args.bpe_vocab)
    bpe_rusit = train_bpe(rusit_file, vocab_size=args.bpe_vocab)
    bpe_ru_stats = analyze_bpe(ru_texts, bpe_ru, 'ru')
    bpe_rusit_stats = analyze_bpe(rusit_texts, bpe_rusit, 'rusit')

    # Particle BPE decomposition
    particles = ["не","был","буд","кон","ста","ся","би","ли","уже","ещё"]
    particle_bpe = {p: bpe_rusit.encode(p).tokens for p in particles}

    report = {
        "pairs": len(pairs),
        "word_ru": word_ru,
        "word_rusit": word_rusit,
        "bpe_ru": bpe_ru_stats,
        "bpe_rusit": bpe_rusit_stats,
        "rusit_particle_bpe": particle_bpe,
        "notes": [
            "Словные токены извлечены regex; числа/пунктуация учитываются как токены.",
            "BPE обучен отдельно на RU и RUSIT с одинаковым vocab_size.",
            "Корпус RUSIT получен rule-based teacher (rusit v5.3.1)."
        ],
    }
    (out / 'tokenizer_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    bpe_ru.save(str(out / 'bpe_ru.json'))
    bpe_rusit.save(str(out / 'bpe_rusit.json'))
    print(json.dumps({
        'pairs': len(pairs),
        'ru_types': word_ru['types'], 'rusit_types': word_rusit['types'],
        'ru_ttr': word_ru['type_token_ratio'], 'rusit_ttr': word_rusit['type_token_ratio'],
        'ru_fertility': bpe_ru_stats['fertility_tokens_per_word'],
        'rusit_fertility': bpe_rusit_stats['fertility_tokens_per_word'],
        'particle_bpe': particle_bpe,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
