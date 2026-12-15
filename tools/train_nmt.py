#!/usr/bin/env python3
"""Дообучение seq2seq (MarianMT/T5-like) на корпусе RU->RUSIT."""
from __future__ import annotations
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import argparse, json
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model', default='Helsinki-NLP/opus-mt-ru-uk')
    ap.add_argument('--data', default='data/nmt', help='директория с train.jsonl/val.jsonl/test.jsonl')
    ap.add_argument('--output', default='models/rusit-ru-marian')
    ap.add_argument('--epochs', type=float, default=3)
    ap.add_argument('--batch-size', type=int, default=8)
    ap.add_argument('--lr', type=float, default=3e-5)
    ap.add_argument('--max-length', type=int, default=128)
    ap.add_argument('--fp16', action='store_true')
    ap.add_argument('--grad-accum', type=int, default=1)
    ap.add_argument('--eval-steps', type=int, default=500)
    ap.add_argument('--save-steps', type=int, default=500)
    ap.add_argument('--logging-steps', type=int, default=50)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--resume-from', default=None, help='путь к чекпоинту для продолжения обучения (или True для последнего в --output)')
    args=ap.parse_args()

    try:
        from datasets import load_dataset
        from transformers import (AutoModelForSeq2SeqLM, AutoTokenizer, DataCollatorForSeq2Seq,
                                  Seq2SeqTrainer, Seq2SeqTrainingArguments)
    except ImportError as e:
        raise SystemExit('NMT-зависимости не установлены. Установите: pip install -e ".[nmt]"') from e

    data_dir=Path(args.data)
    data_files={'train': str(data_dir/'train.jsonl'), 'validation': str(data_dir/'val.jsonl')}
    if (data_dir/'test.jsonl').exists():
        data_files['test']=str(data_dir/'test.jsonl')
    ds=load_dataset('json', data_files=data_files)

    tok=AutoTokenizer.from_pretrained(args.model)
    model=AutoModelForSeq2SeqLM.from_pretrained(args.model)

    def preprocess(batch):
        inp = tok(batch['ru'], truncation=True, max_length=args.max_length)
        labels = tok(text_target=batch['rusit'], truncation=True, max_length=args.max_length)
        inp['labels'] = labels['input_ids']
        return inp

    cols = ds['train'].column_names
    ds_tok = ds.map(preprocess, batched=True, remove_columns=cols)

    training_args = Seq2SeqTrainingArguments(
        output_dir=args.output,
        eval_strategy='steps',
        save_strategy='steps',
        learning_rate=args.lr,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        num_train_epochs=args.epochs,
        weight_decay=0.01,
        predict_with_generate=True,
        fp16=args.fp16,
        eval_steps=args.eval_steps,
        save_steps=args.save_steps,
        logging_steps=args.logging_steps,
        save_total_limit=2,
        seed=args.seed,
        report_to=[],
    )
    collator = DataCollatorForSeq2Seq(tok, model=model)
    trainer = Seq2SeqTrainer(model=model, args=training_args, train_dataset=ds_tok['train'], eval_dataset=ds_tok['validation'], processing_class=tok, data_collator=collator)
    resume = args.resume_from
    if isinstance(resume, str) and resume.lower() == 'true':
        resume = True
    trainer.train(resume_from_checkpoint=resume)
    trainer.save_model(args.output)
    tok.save_pretrained(args.output)
    metrics = trainer.evaluate()
    Path(args.output).mkdir(parents=True, exist_ok=True)
    (Path(args.output)/'eval_metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(metrics,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
