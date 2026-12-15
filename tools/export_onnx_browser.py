#!/usr/bin/env python3
"""Экспорт MarianMT чекпоинта в ONNX (q8) для браузерного демо (Transformers.js).

Готовит папку demo/browser/model/:
  - onnx/encoder_model_quantized.onnx
  - onnx/decoder_model_quantized.onnx
  - tokenizer.json (Unigram, совместим с Transformers.js)
  - config.json, generation_config.json, tokenizer_config.json, vocab.json, *.spm

Запуск (из корня репо):
  python3 tools/export_onnx_browser.py \
    --model /content/drive/MyDrive/diplom/rusit/checkpoint-6000 \
    --out demo/browser/model
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def build_tokenizer_json(model_dir: Path, out_path: Path) -> None:
    import sentencepiece as spm

    srcsp = spm.SentencePieceProcessor()
    srcsp.load(str(model_dir / "source.spm"))
    tgtsp = spm.SentencePieceProcessor()
    tgtsp.load(str(model_dir / "target.spm"))
    vocab = json.loads((model_dir / "vocab.json").read_text(encoding="utf-8"))

    id_to_piece = [None] * len(vocab)
    for piece, idx in vocab.items():
        if idx < len(id_to_piece):
            id_to_piece[idx] = piece

    src_scores = {srcsp.id_to_piece(i): float(srcsp.get_score(i)) for i in range(srcsp.get_piece_size())}
    tgt_scores = {tgtsp.id_to_piece(i): float(tgtsp.get_score(i)) for i in range(tgtsp.get_piece_size())}

    vocab_list = []
    for i, piece in enumerate(id_to_piece):
        if piece is None:
            piece = f"<extra_{i}>"
        if piece in ("</s>", "<unk>", "<pad>"):
            score = 0.0
        elif piece in src_scores:
            # Важно: для source-токенизации используем score из source.spm.
            score = src_scores[piece]
        elif piece in tgt_scores:
            # target-only токены делаем очень маловероятными при source-токенизации.
            score = -1e6
        else:
            score = -1e6
        vocab_list.append([piece, score])

    eos_id = vocab.get("</s>", 0)
    unk_id = vocab.get("<unk>", 1)
    pad_id = vocab.get("<pad>", len(vocab) - 1)

    tokenizer = {
        "version": "1.0",
        "truncation": None,
        "padding": None,
        "added_tokens": [
            {"id": eos_id, "content": "</s>", "single_word": False, "lstrip": False, "rstrip": False, "normalized": False, "special": True},
            {"id": unk_id, "content": "<unk>", "single_word": False, "lstrip": False, "rstrip": False, "normalized": False, "special": True},
            {"id": pad_id, "content": "<pad>", "single_word": False, "lstrip": False, "rstrip": False, "normalized": False, "special": True},
        ],
        "normalizer": None,
        "pre_tokenizer": {
            "type": "Sequence",
            "pretokenizers": [
                {"type": "WhitespaceSplit"},
                {"type": "Metaspace", "replacement": "▁", "prepend_scheme": "always", "split": True},
            ],
        },
        "post_processor": {
            "type": "TemplateProcessing",
            "single": [
                {"Sequence": {"id": "A", "type_id": 0}},
                {"SpecialToken": {"id": "</s>", "type_id": 0}},
            ],
            "pair": [
                {"Sequence": {"id": "A", "type_id": 0}},
                {"SpecialToken": {"id": "</s>", "type_id": 0}},
                {"Sequence": {"id": "B", "type_id": 0}},
                {"SpecialToken": {"id": "</s>", "type_id": 0}},
            ],
            "special_tokens": {"</s>": {"id": "</s>", "ids": [eos_id], "tokens": ["</s>"]}},
        },
        "decoder": {"type": "Metaspace", "replacement": "▁", "prepend_scheme": "always", "split": True},
        "model": {"type": "Unigram", "unk_id": unk_id, "vocab": vocab_list},
    }
    out_path.write_text(json.dumps(tokenizer, ensure_ascii=False), encoding="utf-8")
    print(f"tokenizer.json: vocab={len(vocab_list)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Путь к HF/Trainer чекпоинту MarianMT")
    ap.add_argument("--out", default="demo/browser/model", help="Папка назначения")
    ap.add_argument("--opset", type=int, default=17)
    ap.add_argument("--skip-export", action="store_true", help="Не запускать optimum export (использовать уже готовый ONNX в tmp)")
    ap.add_argument("--tmp", default="/tmp/rusit-onnx-browser", help="Временная папка для ONNX")
    args = ap.parse_args()

    model_dir = Path(args.model).resolve()
    out_dir = Path(args.out).resolve()
    tmp = Path(args.tmp)
    tmp_q = Path(str(tmp) + "-q")

    if not args.skip_export:
        if tmp.exists():
            shutil.rmtree(tmp)
        if tmp_q.exists():
            shutil.rmtree(tmp_q)
        subprocess.check_call([
            sys.executable, "-m", "optimum.exporters.onnx",
            "--model", str(model_dir),
            "--task", "seq2seq-lm",
            "--opset", str(args.opset),
            str(tmp),
        ])
        subprocess.check_call([
            "optimum-cli", "onnxruntime", "quantize",
            "--onnx_model", str(tmp),
            "--avx2",
            "-o", str(tmp_q),
        ])
    else:
        if not tmp_q.exists():
            raise SystemExit(f"Не найдена папка {tmp_q}. Сначала запустите без --skip-export.")

    (out_dir / "onnx").mkdir(parents=True, exist_ok=True)
    # копируем квантизованные ONNX
    for name in ["encoder_model_quantized.onnx", "decoder_model_quantized.onnx"]:
        src = tmp_q / name
        if not src.exists():
            raise SystemExit(f"Нет файла {src}")
        shutil.copy2(src, out_dir / "onnx" / name)
        print(f"copied {name}")

    # конфиги/токенизатор
    for name in ["config.json", "generation_config.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.json", "source.spm", "target.spm"]:
        src = model_dir / name
        if src.exists():
            shutil.copy2(src, out_dir / name)
            print(f"copied {name}")

    # tokenizer.json (нужен Transformers.js)
    build_tokenizer_json(model_dir, out_dir / "tokenizer.json")

    print(f"Готово: {out_dir}")
    print("Запуск демо: cd demo/browser && python3 -m http.server 8000")


if __name__ == "__main__":
    main()
