#!/usr/bin/env python3
"""PCA/t-SNE визуализации для FastText (gensim) моделей RU и RUSIT."""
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

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from gensim.models import FastText
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE

WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+(?:-[А-Яа-яЁёA-Za-z]+)?")
PARTICLES = {"не","был","буд","кон","ста","ся","би","ли","уже","ещё","еще","да","вы","по"}


def top_words(texts: list[str], n: int) -> list[str]:
    c = Counter()
    for t in texts:
        c.update(w.lower().replace('ё','e') for w in WORD_RE.findall(t))
    return [w for w,_ in c.most_common(n)]


def pick_words(model: FastText, texts: list[str], extra: list[str], limit: int) -> list[str]:
    words = []
    for w in extra:
        w = w.lower().replace('ё','e')
        if w in model.wv and w not in words:
            words.append(w)
    for w in top_words(texts, limit*3):
        if w in model.wv and w not in words:
            words.append(w)
        if len(words) >= limit:
            break
    return words[:limit]


def project(vectors, method: str, seed: int, perplexity: int):
    import numpy as np
    X = np.asarray(vectors)
    if method == 'pca':
        return PCA(n_components=2, random_state=seed).fit_transform(X)
    n = len(X)
    perp = min(perplexity, max(5, (n - 1) // 3))
    return TSNE(n_components=2, perplexity=perp, learning_rate='auto', init='pca', random_state=seed).fit_transform(X)


def plot(points, words, title, out: Path, highlight: set[str]):
    plt.figure(figsize=(10, 8))
    xs = points[:,0]
    ys = points[:,1]
    colors = ['tab:red' if w in highlight else 'tab:blue' for w in words]
    sizes = [28 if w in highlight else 10 for w in words]
    plt.scatter(xs, ys, c=colors, s=sizes, alpha=0.7)
    # annotate highlights and a few top points
    for i, w in enumerate(words):
        if w in highlight or i < 40:
            plt.text(xs[i], ys[i], w, fontsize=8, alpha=0.85)
    plt.title(title)
    plt.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out, dpi=180)
    plt.close()


def analyze_model(name: str, model_path: Path, texts: list[str], out_dir: Path, seed: int, limit: int, extra: list[str]):
    model = FastText.load(str(model_path))
    words = pick_words(model, texts, extra, limit)
    vectors = [model.wv[w] for w in words]
    results = {"name": name, "model": str(model_path), "points": len(words), "words": words[:50]}
    highlight = set(extra)
    for method in ['pca','tsne']:
        pts = project(vectors, method, seed=seed, perplexity=30)
        plot_path = out_dir / f"{name}_{method}.png"
        plot(pts, words, f"{name.upper()} {method.upper()} (n={len(words)})", plot_path, highlight)
        csv_path = out_dir / f"{name}_{method}.csv"
        with csv_path.open('w', encoding='utf-8') as f:
            f.write('word,x,y,highlight\n')
            for w,(x,y) in zip(words, pts):
                f.write(f"{w},{x:.6f},{y:.6f},{int(w in highlight)}\n")
        results[f"{method}_png"] = str(plot_path)
        results[f"{method}_csv"] = str(csv_path)

    # nearest neighbors for key tokens
    nn = {}
    for w in extra:
        if w in model.wv:
            nn[w] = model.wv.most_similar(w, topn=10)
    results['nearest_neighbors'] = nn
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ru-model', required=True)
    ap.add_argument('--rusit-model', required=True)
    ap.add_argument('--pairs', required=True)
    ap.add_argument('--out', default='reports/nlp')
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--limit', type=int, default=250)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pairs = [json.loads(l) for l in Path(args.pairs).read_text(encoding='utf-8').splitlines() if l.strip()]
    ru_texts = [p['ru'] for p in pairs]
    rusit_texts = [p['rusit'] for p in pairs]

    ru_extra = ['я','ты','он','она','мы','читать','книга','дом','город','друг','был','буду','не','уже','где','вопрос']
    rusit_extra = ['я','ты','он','она','мы','чити','книга','дом','город','друг','был','буд','кон','ста','ся','би','ли','не','уже','где']

    report = {
        'seed': args.seed,
        'limit': args.limit,
        'ru': analyze_model('ru', Path(args.ru_model), ru_texts, out, args.seed, args.limit, ru_extra),
        'rusit': analyze_model('rusit', Path(args.rusit_model), rusit_texts, out, args.seed, args.limit, rusit_extra),
        'notes': [
            'PCA линейна и детерминирована; t-SNE зависит от perplexity/random_state.',
            'Аннотированы выделенные слова и первые 40 частотных точек.',
        ]
    }
    (out / 'embeddings_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'out': str(out), 'ru_points': report['ru']['points'], 'rusit_points': report['rusit']['points']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
