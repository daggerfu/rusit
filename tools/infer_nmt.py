#!/usr/bin/env python3
"""Инференс NMT-модели RU->RUSIT."""
from __future__ import annotations
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import argparse
from pathlib import Path

def load_model(model_name: str, device: str):
    try:
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        import torch
    except ImportError as e:
        raise SystemExit('NMT-зависимости не установлены. Установите: pip install -e ".[nmt]"') from e
    tok = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
    if device == 'auto':
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model.to(device)
    model.eval()
    return tok, model, device, torch

def translate_texts(texts, tok, model, device, torch, max_length=128, num_beams=4):
    outs=[]
    for t in texts:
        batch = tok(t, return_tensors='pt', truncation=True, max_length=max_length).to(device)
        with torch.no_grad():
            gen = model.generate(**batch, max_length=max_length, num_beams=num_beams)
        outs.append(tok.decode(gen[0], skip_special_tokens=True).strip())
    return outs

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model', required=True, help='Путь или HF id модели')
    ap.add_argument('--text')
    ap.add_argument('--input')
    ap.add_argument('--output')
    ap.add_argument('--device', default='auto')
    ap.add_argument('--max-length', type=int, default=128)
    ap.add_argument('--num-beams', type=int, default=4)
    args=ap.parse_args()
    if not args.text and not args.input:
        ap.error('нужен --text или --input')
    tok, model, device, torch = load_model(args.model, args.device)
    texts=[args.text] if args.text else Path(args.input).read_text(encoding='utf-8').splitlines()
    out = translate_texts(texts, tok, model, device, torch, args.max_length, args.num_beams)
    if args.output:
        Path(args.output).write_text('\n'.join(out) + ('\n' if out else ''), encoding='utf-8')
    else:
        for line in out:
            print(line)

if __name__=='__main__':
    main()
