#!/usr/bin/env python3
"""Дополнительный разбор BPE: фрагментация и число токенов на предложение.

Использует уже обученные токенизаторы из reports/nlp/bpe_*.json и корпус
data/nlp/pairs.jsonl. Рисунки сохраняются в book/figures/.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from tokenizers import Tokenizer

WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?", re.UNICODE)


def norm(text: str) -> str:
    return text.lower().replace("ё", "е")


def frag_hist(texts: list[str], tokenizer: Tokenizer) -> Counter:
    """Распределение слов по числу BPE-частей (5+ объединяются)."""
    hist: Counter = Counter()
    for text in texts:
        for word in WORD_RE.findall(norm(text)):
            n = len(tokenizer.encode(word).tokens)
            hist[min(n, 5)] += 1
    return hist


def full_token_count(texts: list[str], tokenizer: Tokenizer) -> int:
    """Число BPE-токенов при кодировании целого предложения."""
    return sum(len(tokenizer.encode(norm(t)).tokens) for t in texts)


def main() -> None:
    pairs = [json.loads(line) for line in (ROOT / "data/nlp/pairs.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ru = [p["ru"] for p in pairs]
    rusit = [p["rusit"] for p in pairs]
    rep = json.loads((ROOT / "reports/nlp/tokenizer_report.json").read_text(encoding="utf-8"))

    tok_ru = Tokenizer.from_file(str(ROOT / "reports/nlp/bpe_ru.json"))
    tok_rusit = Tokenizer.from_file(str(ROOT / "reports/nlp/bpe_rusit.json"))

    h_ru = frag_hist(ru, tok_ru)
    h_rusit = frag_hist(rusit, tok_rusit)
    full_ru = full_token_count(ru, tok_ru)
    full_rusit = full_token_count(rusit, tok_rusit)

    extra = {
        "sentences": len(pairs),
        "fragment_hist_ru": {str(k): v for k, v in sorted(h_ru.items())},
        "fragment_hist_rusit": {str(k): v for k, v in sorted(h_rusit.items())},
        "full_bpe_tokens_ru": full_ru,
        "full_bpe_tokens_rusit": full_rusit,
        "full_bpe_tokens_per_sentence_ru": round(full_ru / len(pairs), 4),
        "full_bpe_tokens_per_sentence_rusit": round(full_rusit / len(pairs), 4),
        "word_bpe_tokens_per_sentence_ru": round(rep["bpe_ru"]["bpe_tokens"] / len(pairs), 4),
        "word_bpe_tokens_per_sentence_rusit": round(rep["bpe_rusit"]["bpe_tokens"] / len(pairs), 4),
    }
    (ROOT / "reports/nlp/bpe_extra.json").write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding="utf-8")

    fig_dir = ROOT / "book/figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    # 1. Фрагментация: доля слов с 1, 2, 3, 4, 5+ BPE-частями.
    labels = ["1", "2", "3", "4", "5+"]
    total_ru = sum(h_ru.values())
    total_rs = sum(h_rusit.values())
    vals_ru = [h_ru.get(i, 0) / total_ru * 100 for i in range(1, 6)]
    vals_rs = [h_rusit.get(i, 0) / total_rs * 100 for i in range(1, 6)]
    x = range(len(labels))
    w = 0.35
    plt.figure(figsize=(7.5, 4.5))
    plt.bar([i - w / 2 for i in x], vals_ru, width=w, label="RU", color="#4c78a8")
    plt.bar([i + w / 2 for i in x], vals_rs, width=w, label="RUSIT", color="#f58518")
    plt.xticks(list(x), labels)
    plt.xlabel("BPE-частей на слово")
    plt.ylabel("доля слов, %")
    plt.title("Фрагментация слов BPE (vocab=2000)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(fig_dir / "p4_bpe_fragmentation_hist.png", dpi=180)
    plt.close()

    # 2. Токены на предложение: слова, BPE по словам, BPE по всему тексту.
    groups = ["слов\n(regex)", "BPE по словам", "BPE всё\nпредложение"]
    ru_vals = [
        rep["bpe_ru"]["words"] / len(pairs),
        extra["word_bpe_tokens_per_sentence_ru"],
        extra["full_bpe_tokens_per_sentence_ru"],
    ]
    rs_vals = [
        rep["bpe_rusit"]["words"] / len(pairs),
        extra["word_bpe_tokens_per_sentence_rusit"],
        extra["full_bpe_tokens_per_sentence_rusit"],
    ]
    x = range(len(groups))
    plt.figure(figsize=(7.5, 4.5))
    plt.bar([i - w / 2 for i in x], ru_vals, width=w, label="RU", color="#4c78a8")
    plt.bar([i + w / 2 for i in x], rs_vals, width=w, label="RUSIT", color="#f58518")
    plt.xticks(list(x), groups)
    plt.ylabel("в среднем на предложение")
    plt.title("RUSIT: больше слов, но меньше BPE-токенов")
    for i, (a, b) in enumerate(zip(ru_vals, rs_vals)):
        plt.text(i - w / 2, a, f"{a:.2f}", ha="center", va="bottom", fontsize=8)
        plt.text(i + w / 2, b, f"{b:.2f}", ha="center", va="bottom", fontsize=8)
    plt.legend()
    plt.tight_layout()
    plt.savefig(fig_dir / "p4_bpe_per_sentence.png", dpi=180)
    plt.close()

    # 3. Абсолютные объёмы BPE-токенов (обновить под текущий отчёт).
    plt.figure(figsize=(7, 4.5))
    bars = plt.bar(
        ["RU", "RUSIT"],
        [rep["bpe_ru"]["bpe_tokens"], rep["bpe_rusit"]["bpe_tokens"]],
        color=["#4c78a8", "#f58518"],
    )
    plt.title("BPE-токены по словам корпуса (vocab=2000, 6000 предложений)")
    plt.ylabel("BPE-токенов")
    for bar, value in zip(bars, [rep["bpe_ru"]["bpe_tokens"], rep["bpe_rusit"]["bpe_tokens"]]):
        plt.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{value:,}", ha="center", va="bottom")
    plt.tight_layout()
    plt.savefig(fig_dir / "p4_bpe_totals.png", dpi=180)
    plt.close()

    print(json.dumps(extra, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
