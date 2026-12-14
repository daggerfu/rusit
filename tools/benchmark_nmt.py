#!/usr/bin/env python3
"""Сравнение конфигураций NMT RU→RUSIT на одной фиксированной выборке."""
from __future__ import annotations

import argparse
import gc
import json
import random
import time
from pathlib import Path

CONFIGS = [
    {"name": "marian_uk_lr3e5_b8", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 3e-5, "bs": 8, "steps": 600, "data": 8000, "maxlen": 96},
    {"name": "marian_uk_lr1e4_b8", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 1e-4, "bs": 8, "steps": 600, "data": 8000, "maxlen": 96},
    {"name": "marian_uk_lr5e5_b8", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 5e-5, "bs": 8, "steps": 600, "data": 8000, "maxlen": 96},
    {"name": "marian_uk_lr1e4_b16", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 1e-4, "bs": 16, "steps": 400, "data": 8000, "maxlen": 96},
    {"name": "marian_uk_lr3e5_lora", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 2e-4, "bs": 8, "steps": 600, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "marian_uk_lr1e4_data20k", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 1e-4, "bs": 8, "steps": 1200, "data": 20000, "maxlen": 96},
    {"name": "marian_uk_lr3e5_data40k", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 3e-5, "bs": 8, "steps": 1500, "data": 40000, "maxlen": 96},
    {"name": "marian_en_lr3e5_b8", "model": "Helsinki-NLP/opus-mt-ru-en", "lr": 3e-5, "bs": 8, "steps": 600, "data": 8000, "maxlen": 96},
    {"name": "mt5_small_lr1e4", "model": "google/mt5-small", "lr": 1e-4, "bs": 8, "steps": 600, "data": 8000, "maxlen": 96},
    {"name": "mt5_small_lr5e5_long", "model": "google/mt5-small", "lr": 5e-5, "bs": 8, "steps": 1200, "data": 16000, "maxlen": 96},
    {"name": "mt5_base_lora", "model": "google/mt5-base", "lr": 1e-4, "bs": 4, "steps": 500, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "mt5_large_lora", "model": "google/mt5-large", "lr": 1e-4, "bs": 2, "steps": 350, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "nllb600_lora_ru", "model": "facebook/nllb-200-distilled-600M", "lr": 1e-4, "bs": 4, "steps": 500, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "nllb600_lora_ru_lr2e4", "model": "facebook/nllb-200-distilled-600M", "lr": 2e-4, "bs": 4, "steps": 500, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "nllb600_lora_long", "model": "facebook/nllb-200-distilled-600M", "lr": 1e-4, "bs": 4, "steps": 900, "data": 16000, "maxlen": 96, "lora": 16},
    {"name": "nllb13b_lora", "model": "facebook/nllb-200-distilled-1.3B", "lr": 1e-4, "bs": 2, "steps": 300, "data": 8000, "maxlen": 96, "lora": 8},
    {"name": "mbart50_lora_ru", "model": "facebook/mbart-large-50-many-to-many-mmt", "lr": 1e-4, "bs": 4, "steps": 500, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "mbart50_lora_ru_lr2e4", "model": "facebook/mbart-large-50-many-to-many-mmt", "lr": 2e-4, "bs": 4, "steps": 500, "data": 8000, "maxlen": 96, "lora": 16},
    {"name": "mbart50_lora_long", "model": "facebook/mbart-large-50-many-to-many-mmt", "lr": 1e-4, "bs": 4, "steps": 900, "data": 16000, "maxlen": 96, "lora": 16},
    {"name": "marian_uk_lr1e4_max128", "model": "Helsinki-NLP/opus-mt-ru-uk", "lr": 1e-4, "bs": 8, "steps": 700, "data": 10000, "maxlen": 128},
    {
        "name": "marian_uk_continue_lr1e5",
        "model": "/content/drive/MyDrive/diplom/rusit",
        "lr": 1e-5,
        "bs": 8,
        "steps": 700,
        "data": 16000,
        "maxlen": 96,
    },
]


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def lang_settings(model_name: str):
    if "nllb" in model_name:
        return "nllb", "rus_Cyrl", "rus_Cyrl"
    if "mbart" in model_name:
        return "mbart", "ru_RU", "ru_RU"
    if "mt5" in model_name:
        return "mt5", None, None
    return "marian", None, None


def choose_lora_targets(model) -> list[str]:
    names = {n.split(".")[-1] for n, _ in model.named_modules()}
    groups = [
        ["q_proj", "k_proj", "v_proj", "o_proj", "fc1", "fc2"],
        ["q", "k", "v", "o", "wi", "wo"],
        ["SelfAttention.q", "SelfAttention.k", "SelfAttention.v"],
    ]
    for group in groups:
        if any(t in names for t in group):
            return [t for t in group if t in names]
    return sorted(n for n in names if n in {"fc1", "fc2", "q_proj", "v_proj"})


def count_params(model) -> tuple[int, int]:
    total = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return total, trainable


def evaluate(rows, tok, model, device, torch, max_length: int, forced_bos_id, batch_size: int = 16):
    import sacrebleu
    from rusit.validator import RusitValidator

    src = [r["ru"] for r in rows]
    ref = [r["rusit"] for r in rows]
    preds = []
    old_side = tok.padding_side
    tok.padding_side = "left"
    model.eval()
    with torch.no_grad():
        for i in range(0, len(src), batch_size):
            batch = tok(src[i:i + batch_size], return_tensors="pt", truncation=True, max_length=max_length).to(device)
            gen = model.generate(
                **batch,
                max_length=max_length,
                num_beams=4,
                forced_bos_token_id=forced_bos_id,
            )
            preds.extend(tok.decode(g, skip_special_tokens=True).strip() for g in gen)
    tok.padding_side = old_side
    validator = RusitValidator()
    valid = sum(1 for p in preds if validator.validate(p).ok)
    exact = sum(1 for p, r in zip(preds, ref) if p.strip() == r.strip())
    return {
        "count": len(rows),
        "chrf": round(sacrebleu.corpus_chrf(preds, [ref]).score, 3),
        "bleu": round(sacrebleu.corpus_bleu(preds, [ref]).score, 3),
        "exact_match": round(exact / max(1, len(rows)), 4),
        "validator_pass_rate": round(valid / max(1, len(rows)), 4),
        "samples": [{"ru": s, "pred": p, "ref": r} for s, p, r in list(zip(src, preds, ref))[:5]],
    }


def run_one(cfg: dict, train_rows, eval_rows, args, out_path: Path) -> dict:
    import torch
    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForSeq2SeqLM,
        AutoTokenizer,
        DataCollatorForSeq2Seq,
        Seq2SeqTrainer,
        Seq2SeqTrainingArguments,
    )

    started = time.time()
    result = {"name": cfg["name"], "status": "ok", **cfg}
    model_name = cfg["model"]
    kind, src_lang, tgt_lang = lang_settings(model_name)
    max_length = cfg.get("maxlen", args.max_length)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    try:
        tok = AutoTokenizer.from_pretrained(model_name)
        if kind in {"nllb", "mbart"}:
            tok.src_lang = src_lang
            tok.tgt_lang = tgt_lang
        model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
        if cfg.get("lora"):
            targets = choose_lora_targets(model)
            lcfg = LoraConfig(
                task_type=TaskType.SEQ_2_SEQ_LM,
                r=int(cfg["lora"]),
                lora_alpha=int(cfg["lora"]) * 2,
                lora_dropout=0.05,
                target_modules=targets,
            )
            model = get_peft_model(model, lcfg)
        if cfg.get("lora") is not None or "1.3B" in model_name:
            # при gradient checkpointing эмбеддинги должны требовать градиенты,
            # иначе до PEFT-слоя не придёт backprop
            if hasattr(model, "enable_input_require_grads"):
                model.enable_input_require_grads()
        total, trainable = count_params(model)
        result["params"] = total
        result["trainable_params"] = trainable

        def preprocess(batch):
            enc = tok(batch["ru"], truncation=True, max_length=max_length)
            labels = tok(text_target=batch["rusit"], truncation=True, max_length=max_length)
            enc["labels"] = labels["input_ids"]
            return enc

        ds = Dataset.from_list(train_rows[:cfg["data"]])
        ds_tok = ds.map(preprocess, batched=True, remove_columns=ds.column_names)
        collator = DataCollatorForSeq2Seq(tok, model=model, label_pad_token_id=-100)
        targs = Seq2SeqTrainingArguments(
            output_dir=str(Path(args.output_root) / cfg["name"]),
            overwrite_output_dir=True,
            max_steps=int(cfg["steps"]),
            per_device_train_batch_size=int(cfg["bs"]),
            learning_rate=float(cfg["lr"]),
            warmup_ratio=0.03,
            weight_decay=0.01,
            optim="adamw_torch",
            fp16=device == "cuda" and args.fp16,
            gradient_checkpointing=cfg.get("lora") is not None or "1.3B" in model_name,
            logging_steps=10**6,
            save_strategy="no",
            eval_strategy="no",
            report_to=[],
            seed=args.seed,
            dataloader_num_workers=0,
        )
        trainer = Seq2SeqTrainer(
            model=model,
            args=targs,
            train_dataset=ds_tok,
            processing_class=tok,
            data_collator=collator,
        )
        train_metrics = trainer.train()
        result["train_loss"] = round(float(train_metrics.training_loss), 4)
        forced_bos_id = None
        if kind == "nllb" and hasattr(tok, "lang_code_to_id"):
            forced_bos_id = tok.lang_code_to_id.get(tgt_lang)
        elif kind == "mbart" and hasattr(tok, "lang_code_to_id"):
            forced_bos_id = tok.lang_code_to_id.get(tgt_lang)
        result["metrics"] = evaluate(eval_rows, tok, model, device, torch, max_length, forced_bos_id)
    except Exception as e:
        result["status"] = "error"
        result["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        result["seconds"] = round(time.time() - started, 1)
        with out_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        try:
            del tok, model, trainer, ds_tok, ds
        except Exception:
            pass
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/nmt")
    ap.add_argument("--out", default="reports/nmt_benchmark.jsonl")
    ap.add_argument("--output-root", default="/tmp/nmt_bench")
    ap.add_argument("--eval-size", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-length", type=int, default=96)
    ap.add_argument("--fp16", action="store_true")
    ap.add_argument("--only", default="", help="через запятую: имена конфигураций")
    args = ap.parse_args()

    data_dir = Path(args.data)
    train_rows = load_jsonl(data_dir / "train.jsonl")
    eval_rows = load_jsonl(data_dir / "test.jsonl")
    random.Random(args.seed).shuffle(train_rows)
    random.Random(args.seed + 1).shuffle(eval_rows)
    eval_rows = eval_rows[:args.eval_size]
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_root).mkdir(parents=True, exist_ok=True)

    only = {s.strip() for s in args.only.split(",") if s.strip()}
    configs = [c for c in CONFIGS if not only or c["name"] in only]
    print(f"Конфигураций: {len(configs)}, train/sub: {len(train_rows)}, eval: {len(eval_rows)}", flush=True)
    for i, cfg in enumerate(configs, 1):
        print(f"[{i}/{len(configs)}] {cfg['name']}", flush=True)
        res = run_one(cfg, train_rows, eval_rows, args, out_path)
        m = res.get("metrics", {})
        print(json.dumps({
            "name": res["name"], "status": res["status"],
            "chrf": m.get("chrf"), "bleu": m.get("bleu"),
            "exact": m.get("exact_match"), "valid": m.get("validator_pass_rate"),
            "seconds": res["seconds"], "error": res.get("error"),
        }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
