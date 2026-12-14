#!/usr/bin/env python3
"""Оценка NMT RU->RUSIT: chrF/BLEU/exact/validator-pass-rate."""
from __future__ import annotations
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import argparse, json
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--data', required=True, help='JSONL с полями ru, rusit')
    ap.add_argument('--report', default='reports/nmt_eval.json')
    ap.add_argument('--preds', default=None)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--device', default='auto')
    ap.add_argument('--max-length', type=int, default=128)
    args=ap.parse_args()

    try:
        import sacrebleu
    except ImportError as e:
        raise SystemExit('Нужен sacrebleu: pip install -e ".[nmt]"') from e
    from rusit.validator import RusitValidator
    import importlib.util, sys as _sys
    spec2 = importlib.util.spec_from_file_location('tools_nmt_common', str(Path(__file__).with_name('tools_nmt_common.py')))
    common = importlib.util.module_from_spec(spec2); _sys.modules[spec2.name]=common; spec2.loader.exec_module(common)
    load_jsonl = common.load_jsonl
    # import local infer helpers
    spec = importlib.util.spec_from_file_location('infer_nmt', str(Path(__file__).with_name('infer_nmt.py')))
    mod = importlib.util.module_from_spec(spec); sys.modules[spec.name]=mod; spec.loader.exec_module(mod)

    rows = load_jsonl(args.data)
    if args.limit>0: rows = rows[:args.limit]
    src=[r['ru'] for r in rows]
    ref=[r['rusit'] for r in rows]
    tok, model, device, torch = mod.load_model(args.model, args.device)
    pred = mod.translate_texts(src, tok, model, device, torch, max_length=args.max_length)

    validator=RusitValidator()
    valid = sum(1 for p in pred if validator.validate(p).ok)
    exact = sum(1 for p,r in zip(pred,ref) if p.strip()==r.strip())
    report={
        'count': len(rows),
        'exact_match': exact/len(rows) if rows else 0.0,
        'validator_pass_rate': valid/len(rows) if rows else 0.0,
        'chrf': sacrebleu.corpus_chrf(pred,[ref]).score,
        'bleu': sacrebleu.corpus_bleu(pred,[ref]).score,
        'model': args.model,
        'data': args.data,
    }
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if args.preds:
        Path(args.preds).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.preds).open('w',encoding='utf-8') as f:
            for s,p,r in zip(src,pred,ref):
                f.write(json.dumps({'ru':s,'pred':p,'ref':r},ensure_ascii=False)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
