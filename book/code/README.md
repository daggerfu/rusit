# book/code — реализация Части IV (NLP-анализ)

Честная, воспроизводимая реализация анализа из глав 22–25.

## Что здесь есть

- `build_nlp_corpus.py` — строит параллельный корпус RU/RUSIT из `books/*.txt` через rule-based `RusitTranslator`.
- `train_fasttext.py` — обучает FastText-эмбеддинги (gensim) отдельно на RU и RUSIT.
- `visualize_embeddings.py` — строит PCA и t-SNE проекции (sklearn/matplotlib).
- `tokenizer_analysis.py` — анализ словных токенов и BPE (библиотека `tokenizers`).
- `run_all.py` — запускает весь пайплайн по шагам.
- `sync_html_figures.py` — копирует `book/figures/` в `book/out/figures/`, чтобы рисунки отображались и в HTML-сборке (PDF использует `book/figures/` напрямую).

## Зависимости

```bash
python3 -m pip install -e .
python3 -m pip install gensim scikit-learn matplotlib tokenizers
```

## Быстрый запуск (пример)

```bash
python3 book/code/build_nlp_corpus.py --books books --out data/nlp --max-sentences 12000 --seed 42
python3 book/code/train_fasttext.py --input data/nlp/ru.txt --out models/fasttext/ru.model --dim 100 --epochs 10
python3 book/code/train_fasttext.py --input data/nlp/rusit.txt --out models/fasttext/rusit.model --dim 100 --epochs 10
python3 book/code/tokenizer_analysis.py --pairs data/nlp/pairs.jsonl --out reports/nlp
python3 book/code/visualize_embeddings.py --ru-model models/fasttext/ru.model --rusit-model models/fasttext/rusit.model --pairs data/nlp/pairs.jsonl --out reports/nlp
```

Или целиком:

```bash
python3 book/code/run_all.py --max-sentences 12000
```

После `skribisto --project book build` обновить копию рисунков для HTML:

```bash
python3 book/code/sync_html_figures.py
```

## Примечания (честно)

- Корпус РУСИТ строится rule-based переводчиком (`teacher=rule-based-v5.3.1`), поэтому анализ отражает именно текущее поведение translator+лексикона (и его ошибки тоже).
- Для скорости в примерах используется подвыборка предложений; параметры фиксируются в `stats.json`/`report.json`.
- FastText обучается через `gensim.models.FastText` (алгоритм FastText/subword n-grams), а не CLI-бинарником `fasttext`.
- t-SNE зависит от `random_state/perplexity`; картинки — исследовательские, не «доказательство».
