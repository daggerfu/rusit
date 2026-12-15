# Дообучение в Google Colab: запуск и воспроизведение

<div class="callout">
<p><strong>Цель главы.</strong> Дать воспроизводимый сценарий дообучения MarianMT в Google Colab и сохранить его в виде ноутбука/команд, чтобы обучение не было «магией в одном чате».</p>
</div>

## 19.1. Что именно запускается

Цель Colab-прогона — получить рабочий checkpoint модели RU→RUSIT и зафиксировать артефакты:

- ноутбук `notebooks/train_rusit_nmt_colab.ipynb`;
- папка модели `models/rusit-ru-marian/` (или ссылка на Drive/HF Hub);
- лог метрик на val/test;
- несколько инференс-примеров.

## 19.2. Подготовка окружения

В Colab:

```bash
!nvidia-smi
!git clone <REPO_URL> rusit
%cd rusit
!pip -q install -e .
!pip -q install transformers datasets sentencepiece sacrebleu accelerate evaluate
```

Если репозиторий уже загружен вручную, достаточно открыть ноутбук и установить зависимости.

## 19.3. Сбор или загрузка корпуса

Вариант A — собрать корпус прямо в Colab (только книги):

```bash
!python tools/build_parallel_corpus.py --books books --out data/nmt --seed 42 --max-sentences 200000
```

Вариант B — использовать готовый корпус проекта `data/nmt/` (рекомендуется для воспроизведения текущего состояния). Актуальный состав: **75 000 train / 20 000 val / 5 000 test** (100 000 пар), teacher `rule-based-v5.3.1`, источники `books/` + ru-Wikipedia (см. `data/nmt/stats.json`).

Минимальная проверка:

```bash
!wc -l data/nmt/train.jsonl data/nmt/val.jsonl data/nmt/test.jsonl
!python3 -c "import json; print(json.loads(open('data/nmt/train.jsonl').readline()))"
```

## 19.4. Запуск обучения

Базовая команда:

```bash
!python tools/train_nmt.py \
  --model Helsinki-NLP/opus-mt-ru-uk \
  --data data/nmt \
  --output /content/drive/MyDrive/diplom/rusit \
  --epochs 3 \
  --batch-size 8 \
  --lr 3e-5 \
  --max-length 128 \
  --fp16

Продолжение с чекпоинта (если сессия прервалась):

```bash
!python tools/train_nmt.py \
  --model Helsinki-NLP/opus-mt-ru-uk \
  --data data/nmt \
  --output /content/drive/MyDrive/diplom/rusit \
  --epochs 3 \
  --batch-size 8 \
  --lr 3e-5 \
  --max-length 128 \
  --fp16 \
  --resume-from /content/drive/MyDrive/diplom/rusit/checkpoint-6000
```
```

Ожидаемый результат: в `models/rusit-ru-marian/` появятся `config.json`, веса модели, tokenizer files и training args.

### Оценка масштаба перед запуском

Перед обучением полезно оценить бюджет:

- **Параметры модели:** MarianMT `opus-mt-ru-uk` ~74M параметров (порядок). Это практичный размер для Colab T4.
- **Токены:** для 50k пар по ~24 whitespace-токена (RU+RUSIT) и 3 эпох это ~3.6M токенов (грубая оценка); реальный subword-budget выше.
- **Проверка пайплайна:** demo `data/nmt_demo` (200 пар, 1954/2228 whitespace-токенов RU/RUSIT) достаточен для smoke-test скриптов, но не для качества модели.

Подробный расчёт и сравнение с NLLB — в главе 18.

## 19.5. Конфиг дообучения MarianMT

Рекомендуемая стартовая конфигурация (она же зафиксирована в `tools/train_nmt.py`):

| Параметр | Значение | Почему |
|---|---:|---|
| `model_name` | `Helsinki-NLP/opus-mt-ru-uk` | Маленькая, русская source-сторона. |
| `max_source_length` | 128 | Покрывает большинство предложений корпуса. |
| `max_target_length` | 128 | RUSIT обычно не длиннее RU. |
| `learning_rate` | 3e-5 | Консервативно для fine-tuning. |
| `per_device_train_batch_size` | 8 | Обычно помещается в T4; иначе 4. |
| `gradient_accumulation_steps` | 2-4 | Компенсирует малый batch. |
| `num_train_epochs` | 3 | Первый цикл без долгого обучения. |
| `weight_decay` | 0.01 | Регуляризация. |
| `fp16` | `True` на GPU | Экономит память. |
| `save_strategy` | `steps` (напр. 500) | Даёт чекпоинты для resume. |

Для продолжения обучения используется `--resume-from`. Это важно при ограничении Colab-сессии.

## 19.6. Ноутбук как артефакт

Ноутбук `notebooks/train_rusit_nmt_colab.ipynb` должен быть линейным и воспроизводимым. Рекомендуемые ячейки:

1. Проверка GPU.
2. Установка зависимостей.
3. Клонирование/копирование проекта.
4. Сбор корпуса.
5. Smoke-test teacher-перевода.
6. Обучение.
7. Инференс.
8. Оценка.
9. Сохранение модели на Drive.

Такой ноутбук — не замена скриптам, а удобная обёртка для Colab.

## 19.7. Инференс после обучения

```bash
!python tools/infer_nmt.py \
  --model models/rusit-ru-marian \
  --text "Я прочитал новую книгу моего друга."
```

Ожидаемая цель (по смыслу/структуре, проверено на rule-based teacher):

```text
я кон чити ново книга мой у друг.
```

Для ручной проверки полезно прогнать 10-20 предложений из разных зон: время, вопрос, отрицание, пассив, мутатив, посессив.

## 19.8. Сохранение и публикация

Минимум: сохранить модель на Google Drive.

```python
from google.colab import drive
drive.mount('/content/drive')
!cp -r models/rusit-ru-marian /content/drive/MyDrive/rusit-ru-marian
```

Опционально: опубликовать на Hugging Face Hub (если есть токен и решение о публикации). В книге нужно указать точный идентификатор модели/путь.

## 19.9. Типичные проблемы

| Проблема | Причина | Решение |
|---|---|---|
| OOM на GPU | Слишком большой batch/max_length | Уменьшить batch, включить grad accumulation, снизить max_length. |
| Модель копирует русский | Мало шагов/плохой корпус/слишком большой LR | Проверить корпус, LR, увеличить эпохи, проверить labels. |
| Потеря частиц `ли/ся/кон` | Редкость/токенизация/шум | Добавить примеры в train, проверить токенизатор, oversample шаблонов. |
| Долгое обучение | Большой корпус | Ограничить `--max-sentences`, начать с 20k-50k. |
| Colab отключился | Ограничения среды | Сохранять checkpoint'ы, хранить данные на Drive. |

## 19.10. Что фиксировать в книге

В главе нельзя писать «мы обучили модель» без доказательств. Нужно фиксировать:

- команду запуска;
- базовый checkpoint;
- размер корпуса;
- параметры обучения;
- путь к весам;
- пример инференса;
- итоговые метрики.

## 19.11. Фактический прогон (зафиксировано)

Ниже — не шаблон, а зафиксированные артефакты. Тяжёлые веса лежат вне git (Google Drive / локально); в репозиторий попадают код, корпус, небольшие модели/демо и отчёты.

### Прогон A: обучение на корпусе 40k (14 декабря 2026)

**Базовая модель:** `Helsinki-NLP/opus-mt-ru-uk` (MarianMT, ~74M параметров). Веса загружались через `from_pretrained` — дообучение, не обучение с нуля.

**Корпус:** `data/nmt` версии 40 000 пар (36 000 train / 2 000 val / 2 000 test), rule-based teacher v5.3.1, `validator_pass_rate` учителя 0,8689.

**Команда:**

```bash
python3 tools/train_nmt.py \
  --model Helsinki-NLP/opus-mt-ru-uk \
  --data data/nmt \
  --output /content/drive/MyDrive/diplom/rusit \
  --epochs 3 --batch-size 8 --lr 3e-5 --max-length 128 --fp16 \
  --eval-steps 1000 --save-steps 1000 --logging-steps 100
```

**Окружение:** GPU Tesla T4 (15360 MiB), `torch 2.14.1+cu130`, fp16.

**Ход обучения:** 13 500 шагов (3 эпохи). `eval_loss` снизился с 0,4781 (1-я эпоха) до **0,3487** (финал). Чекпоинты сохранялись каждые 1000 шагов. Лог — `train.log`, итог — `eval_metrics.json`.

**Инференс (smoke):**

```text
RU:  Я прочитал новую книгу моего друга.
RUSIT: я кон чити ново книга мой у друг.

RU:  Дом был построен рабочими.
RUSIT: дом был кон строи рабочий.

RU:  Ты читаешь книгу?
RUSIT: ли ты чити книга?
```

Первые два вывода дословно совпали с teacher-эталоном; в третьем верно воспроизведены частица `ли` и каноническая лексема `чити`.

Промежуточный чекпоинт `checkpoint-11000` на 300 примерах test дал `chrF = 88,64`, `BLEU = 76,57`, `exact = 0,3433`, `validator-pass = 0,8533`.

### Прогон B: корпус расширен до 100k (15 декабря 2026)

Корпус пересобран до **100 000 пар** (75 000 train / 20 000 val / 5 000 test, `seed=42`, `use_spacy=false`, teacher `rule-based-v5.3.1`). Источники: `books/` (31 089 train-пар) + добивка ru-Wikipedia streaming (43 911 train-пар); доли в val/test аналогичны. `validator_pass_rate_kept = 0.89824`. Файлы: `data/nmt/{train,val,test}.jsonl`, `data/nmt/stats.json`.

Обучение на 100k в текущей среде **не запускалось** (нет CUDA/GPU). Для продолжения с существующего чекпоинта подготовлен флаг `--resume-from` в `tools/train_nmt.py` (см. §19.4).

### Артефакты CPU/демо (из checkpoint-6000)

- `models/rusit-ru-marian-ct2-int8/` — CTranslate2 int8 (CPU), собран из `checkpoint-6000`; коммитится в репозиторий.
- `tools/web_demo.py` — Flask-демо (серверный инференс CTranslate2 или rule-based).
- `demo/browser/index.html` + `tools/export_onnx_browser.py` — браузерный ONNX/WASM-демо (инференс локально в браузере; веса экспортируются из чекпоинта и не коммитятся).

Это фиксирует воспроизводимую цепочку «данные → обучение (GPU) → CPU/веб-артефакт», даже если финальное дообучение на 100k выполняется отдельно.

## Упражнения

1. Какие артефакты должны остаться после успешного прогона в Colab?
2. Почему недостаточно хранить только ноутбук без сохранённого checkpoint?
3. Какие 10 предложений вы выберете для ручного smoke-test после обучения?
4. Как уменьшить потребление памяти без смены модели?
5. Что нужно записать в книгу, чтобы другой человек повторил обучение?
