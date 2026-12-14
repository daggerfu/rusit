#!/usr/bin/env python3
"""Построение параллельного корпуса RU/RUSIT для NLP-анализа (Часть IV).

Источник RU: books/*.txt
Источник RUSIT: rule-based RusitTranslator (teacher).
"""
from __future__ import annotations

from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import argparse
import json
import random
import re

from rusit import RusitTranslator
from rusit.validator import RusitValidator

SENT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?")


def split_sentences(text: str) -> list[str]:
    parts = SENT_RE.split(text)
    out = []
    for p in parts:
        p = " ".join(p.strip().split())
        if p:
            out.append(p)
    return out


def normalize_text(s: str) -> str:
    s = s.replace("ё", "е").replace("Ё", "Е")
    s = " ".join(s.strip().split())
    return s


def good_sentence(s: str, min_chars: int, max_chars: int, min_words: int) -> bool:
    if len(s) < min_chars or len(s) > max_chars:
        return False
    words = WORD_RE.findall(s)
    if len(words) < min_words:
        return False
    letters = sum(ch.isalpha() for ch in s)
    if letters < max(10, len(s) * 0.5):
        return False
    if not re.search(r"[.!?]$", s):
        # allow but not required
        pass
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--books", default="books")
    ap.add_argument("--out", default="data/nlp")
    ap.add_argument("--max-sentences", type=int, default=12000)
    ap.add_argument("--min-chars", type=int, default=20)
    ap.add_argument("--max-chars", type=int, default=220)
    ap.add_argument("--min-words", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--use-spacy", action="store_true", help="использовать spaCy (по умолчанию выключено для воспроизводимости)")
    args = ap.parse_args()

    random.seed(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    book_files = sorted(Path(args.books).glob("*.txt"))
    ru_candidates: list[tuple[str, str]] = []
    for bf in book_files:
        text = bf.read_text(encoding="utf-8", errors="ignore")
        for s in split_sentences(text):
            s = normalize_text(s)
            if good_sentence(s, args.min_chars, args.max_chars, args.min_words):
                ru_candidates.append((s, bf.name))

    # dedupe by normalized ru
    seen = set()
    uniq = []
    for ru, src in ru_candidates:
        key = ru.lower()
        if key in seen:
            continue
        seen.add(key)
        uniq.append((ru, src))

    random.shuffle(uniq)
    if args.max_sentences > 0:
        uniq = uniq[: max(args.max_sentences * 2, args.max_sentences)]  # extra for filtering

    translator = RusitTranslator(use_spacy=args.use_spacy)
    validator = RusitValidator()

    pairs = []
    invalid = 0
    empty = 0
    for ru, src in uniq:
        rusit = translator.translate(ru, preserve_punctuation=True).strip()
        rusit = normalize_text(rusit)
        if not rusit:
            empty += 1
            continue
        vr = validator.validate(rusit)
        if not vr.ok:
            invalid += 1
            # keep but mark; for NLP corpus we still can keep, but record
        pairs.append({
            "ru": ru,
            "rusit": rusit,
            "source": src,
            "teacher": "rule-based-v5.3.1",
            "validator_ok": vr.ok,
            "validator_errors": vr.errors,
        })
        if len(pairs) >= args.max_sentences:
            break

    # Save
    pairs_path = out / "pairs.jsonl"
    ru_path = out / "ru.txt"
    rusit_path = out / "rusit.txt"
    with pairs_path.open("w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with ru_path.open("w", encoding="utf-8") as f:
        for p in pairs:
            f.write(p["ru"] + "\n")
    with rusit_path.open("w", encoding="utf-8") as f:
        for p in pairs:
            f.write(p["rusit"] + "\n")

    ru_tokens = sum(len(WORD_RE.findall(p["ru"].lower())) for p in pairs)
    rusit_tokens = sum(len(WORD_RE.findall(p["rusit"].lower())) for p in pairs)
    stats = {
        "books_files": len(book_files),
        "candidates_after_filter": len(uniq),
        "pairs": len(pairs),
        "empty_translations": empty,
        "validator_invalid": invalid,
        "validator_pass_rate": round((len(pairs) - invalid) / max(1, len(pairs)), 6),
        "ru_tokens": ru_tokens,
        "rusit_tokens": rusit_tokens,
        "ru_unique_types": len({w.lower() for p in pairs for w in WORD_RE.findall(p["ru"])}),
        "rusit_unique_types": len({w.lower() for p in pairs for w in WORD_RE.findall(p["rusit"])}),
        "seed": args.seed,
        "max_sentences": args.max_sentences,
        "use_spacy": args.use_spacy,
        "teacher": "rule-based-v5.3.1",
    }
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
