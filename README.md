# rusit

Набор утилит для работы с языком **РУСИТ 5.3.1**: переводчик с русского на РУСИТ, валидатор грамматики, токенизатор/объяснитель и инструменты для мини-корпуса.

## Возможности

- `RusitTranslator` — детерминированный русский → РУСИТ переводчик для простых предложений.
- `RusitValidator` — проверка порядка TAM-частиц, незавершённых реляционных частиц и вероятных русских флексий.
- `explain` — классификация токенов как лексем, грамматических частиц, реляционных частиц и пунктуации.
- `repl` / `echo` — интерактивный построчный режим перевода (русский → РУСИТ).
- `corpus` — создание демонстрационного CSV-корпуса и подсчёт точных/валидных переводов.

## CLI

```bash
python3 -m rusit.cli translate "Я прочитал новую книгу моего друга."
# я кон чита новое книга мой у друг.

python3 -m rusit.cli translate --input ru.txt --output rusit.txt
# то же самое: -i ru.txt -o rusit.txt; '-' означает stdin/stdout
# знаки препинания сохраняются

python3 -m rusit.cli translate -i README.md -o README.rusit.md
# Markdown-разметка сохраняется; формат .md определяется автоматически

python3 -m rusit.cli translate -i document.txt --format markdown
# принудительно включить режим Markdown: --format markdown или --markdown

python3 -m rusit.cli translate "Я читаю книгу."
# синтаксический разбор через spaCy включён по умолчанию (нужна модель ru_core_news_sm)

python3 -m rusit.cli translate --no-spacy "Я читаю книгу."
# отключить spaCy и использовать только pymorphy3

python3 -m rusit.cli repl
# интерактивный режим (русский → РУСИТ), выход: Ctrl+D, Ctrl+C или /exit

python3 -m rusit.cli validate "я кон чита книга у брат"

python3 -m rusit.cli explain "ли ты чита книга?"

python3 -m rusit.cli corpus demo corpus.csv
python3 -m rusit.cli corpus score corpus.csv
```

## Python API

```python
from rusit import RusitTranslator, RusitValidator

translator = RusitTranslator()
print(translator.translate("Мы будем строить дом."))
print(translator.translate_markdown("# Заголовок\n\nТекст **жирный**."))

validator = RusitValidator()
print(validator.validate("мы буд строи дом").ok)
```

Единственный лексикон — `rusit_lexicon.json` в корне репозитория; путь по умолчанию относительный, поэтому запускайте из корня или передавайте `lexicon_path` явно.

Для морфологии требуется `pymorphy3`; синтаксический разбор через `spaCy` включён по умолчанию (нужна установленная модель `ru_core_news_sm`, отключение — `use_spacy=False` или `--no-spacy`). Тесты запускаются через `pytest`.

## NMT (RU→RUSIT, эксперимент)

В `tools/` есть экспериментальный контур дообучения seq2seq-модели на teacher-корпусе (`build_parallel_corpus.py` → `train_nmt.py` → `eval_nmt.py`/`infer_nmt.py`).

- Базовая модель: `Helsinki-NLP/opus-mt-ru-uk` (MarianMT).
- Данные: `data/nmt` (RU→RUSIT, teacher `rule-based-v5.3.1`). Целевая сборка: **75 000 train + 20 000 val + 5 000 test** (100 000 пар), источник — предложения из `books/` + добивка из ru-Wikipedia (`wikimedia/wikipedia`, `20231101.ru`, streaming), `seed=42`, `use_spacy=False`, фильтры как в `tools/build_parallel_corpus.py`. Есть также `data/nmt_reverse` (RUSIT→RU).
- Обучение: `python tools/train_nmt.py --data data/nmt --output models/rusit-ru-marian --fp16` (зависимости: `pip install -e ".[nmt]"` или `transformers datasets sentencepiece sacrebleu accelerate evaluate torch`). Для продолжения с чекпоинта: `--resume-from /path/to/checkpoint-6000` (или `True` для последнего чекпоинта в `--output`).

### CPU-инференс (CTranslate2, int8)

Для быстрого инференса на CPU чекпоинт MarianMT можно конвертировать в формат [CTranslate2](https://github.com/OpenNMT/CTranslate2) с int8-квантованием (меньше размер, быстрее на CPU, без PyTorch в горячем цикле).

Конвертация из чекпоинта HF/Trainer:

```bash
pip install ctranslate2 transformers sentencepiece
```

```python
import ctranslate2

converter = ctranslate2.converters.TransformersConverter("/path/to/checkpoint-6000")
converter.convert("/path/to/rusit-ru-marian-ct2-int8", quantization="int8", force=True)
```

В папку с моделью нужно скопировать файлы токенизатора из исходного чекпоинта (`source.spm`, `target.spm`, `vocab.json`, `tokenizer_config.json`, `generation_config.json`).

Инференс:

```python
import ctranslate2
import transformers

model_dir = "/path/to/rusit-ru-marian-ct2-int8"
tok = transformers.AutoTokenizer.from_pretrained(model_dir)
translator = ctranslate2.Translator(model_dir, device="cpu", compute_type="int8", intra_threads=4)

def translate(text, beam_size=4, max_len=128):
    src = tok.convert_ids_to_tokens(tok.encode(text))
    res = translator.translate_batch([src], beam_size=beam_size, max_decoding_length=max_len)
    return tok.decode(tok.convert_tokens_to_ids(res[0].hypotheses[0]), skip_special_tokens=True)

print(translate("Я прочитал новую книгу моего друга."))
# я кон чити ново книга мой друг.
```


### Веб-демо (2 варианта)

#### 1) Flask + CTranslate2 (серверный инференс на CPU)

Локальное веб-демо для ручной проверки перевода: UI в браузере, перевод выполняется на сервере (CTranslate2, int8, CPU) через `/api/translate`. Можно также запустить в режиме rule-based (без нейросети).

```bash
python3 tools/web_demo.py --model models/rusit-ru-marian-ct2-int8 --port 7860
# или rule-based:
python3 tools/web_demo.py --model rule --port 7860
```

Откройте `http://127.0.0.1:7860` (Ctrl+Enter — перевести). Зависимости: `flask` (+ `ctranslate2 transformers sentencepiece` для нейромодели).

#### 2) Браузерный инференс (ONNX Runtime Web, WASM, без сервера перевода)

Статическая страница: модель грузится в браузер и перевод выполняется локально (WASM), запросы на сервер перевода не отправляются.

Файлы: `demo/browser/index.html` + модель в `demo/browser/model/` (ONNX `encoder_model_quantized.onnx` / `decoder_model_quantized.onnx` + `tokenizer.json` и конфиги).

Подготовка модели из чекпоинта:

```bash
pip install optimum[onnxruntime] onnx onnxruntime sentencepiece
python3 tools/export_onnx_browser.py \
  --model /content/drive/MyDrive/diplom/rusit/checkpoint-6000 \
  --out demo/browser/model
```

Запуск (нужен статический HTTP-сервер, `file://` не подойдёт из-за WASM/CORS):

```bash
cd demo/browser
python3 -m http.server 8000
# открыть http://localhost:8000
```

В браузере нажмите «Загрузить модель», затем «Перевести». Первый запуск скачивает веса (~100 МБ, q8) и кэширует их; инференс выполняется локально (ONNX Runtime Web, WASM). Веса модели в git не хранятся (`demo/browser/model/` в `.gitignore`) — генерируются скриптом экспорта.

Параметры собранной CPU-версии (из `checkpoint-6000`: шаг 6000/13500, эпоха 1.33/3, база `Helsinki-NLP/opus-mt-ru-uk`, данные `data/nmt`):

| | Значение |
|---|---|
| Архитектура | MarianMT, 6/6 слоёв, d_model 512, 8 голов, FFN 2048 |
| Параметров | 73.8M |
| Словарь | 57 777 (SentencePiece) |
| Формат | CTranslate2, `int8` |
| Вес модели | 73M (`model.bin`) против 282M (`model.safetensors`) |

> Примечание: эта версия собрана из промежуточного `checkpoint-6000` (единственный чекпоинт, сохранённый в `/content/drive/MyDrive/diplom/rusit/`); при появлении финального чекпоинта конвертацию стоит повторить. Это teacher-модель (цель — rule-based RUSIT), качество нужно оценивать не только по BLEU/chrF, но и по `validator_pass_rate` и ручной проверке.
