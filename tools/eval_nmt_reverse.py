#!/usr/bin/env python3
"""Оценка обратного переводчика RUSIT→RU: chrF/BLEU/exact и кирилличность."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))


def load_jsonl(path):
    rows = []
    for line in _Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--report", default="reports/nmt_reverse_eval.json")
    ap.add_argument("--preds", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--max-length", type=int, default=128)
    ap.add_argument("--batch-size", type=int, default=16)
    args = ap.parse_args()

    import sacrebleu
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    rows = load_jsonl(args.data)
    if args.limit > 0:
        rows = rows[:args.limit]
    src = [r["ru"] for r in rows]      # в обратном корпусе поле ru содержит RUSIT
    ref = [r["rusit"] for r in rows]   # а поле rusit — русский эталон
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForSeq2SeqLM.from_pretrained(args.model)
    device = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    model.to(device)
    model.eval()
    preds = []
    pad_side = tok.padding_side
    tok.padding_side = "left"
    with torch.no_grad():
        for i in range(0, len(src), args.batch_size):
            batch = tok(src[i:i + args.batch_size], return_tensors="pt", truncation=True, max_length=args.max_length).to(device)
            gen = model.generate(**batch, max_length=args.max_length, num_beams=4)
            preds.extend(tok.decode(g, skip_special_tokens=True).strip() for g in gen)
    tok.padding_side = pad_side

    exact = sum(1 for p, r in zip(preds, ref) if p.strip() == r.strip())
    cyr = sum(1 for p in preds if any("а" <= c <= "я" or "А" <= c <= "Я" for c in p))
    report = {
        "count": len(rows),
        "exact_match": round(exact / max(1, len(rows)), 4),
        "chrf": round(sacrebleu.corpus_chrf(preds, [ref]).score, 3),
        "bleu": round(sacrebleu.corpus_bleu(preds, [ref]).score, 3),
        "cyrillic_output_rate": round(cyr / max(1, len(rows)), 4),
        "model": args.model,
        "data": args.data,
        "validator_pass_rate": None,
    }
    _Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    _Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.preds:
        _Path(args.preds).parent.mkdir(parents=True, exist_ok=True)
        with _Path(args.preds).open("w", encoding="utf-8") as f:
            for s, p, r in zip(src, preds, ref):
                f.write(json.dumps({"rusit": s, "pred": p, "ref": r}, ensure_ascii=False) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
