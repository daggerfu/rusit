# Ядро переводчика: конвейер и миксины

<div class="callout">
<p><strong>Цель главы.</strong> Разобрать, как устроен <span class="code">RusitTranslator</span>: из каких mixin-ов он состоит, что происходит внутри <span class="code">translate()</span> и где искать нужный этап при отладке.</p>
</div>

## 13.1. Композиция класса

Главный класс переводчика объявлен в <span class="code">rusit/translator.py</span> как композиция четырёх mixin-ов:

```python
class RusitTranslator(SpacyMixin, SyntaxMixin, VerbsMixin, NominalsMixin):
```

Такое разделение не меняет внешний API, но раскладывает ответственность:

| Mixin / модуль | Ответственность |
|---|---|
| `NominalsMixin` (`translator_nominals.py`) | Существительные, прилагательные, местоимения, числа/кванторы, падежные fallback-правила. |
| `VerbsMixin` (`translator_verbs.py`) | Глаголы: время, вид, завершённость, императив, мутатив, возвратность, служебные частицы. |
| `SyntaxMixin` (`translator_syntax.py`) | Синтаксические перестройки: SVO, посессив, пассивный агент, fronting, порядок группы. |
| `SpacyMixin` (`translator_spacy.py`) | Доступ к spaCy doc/token/morph/dependency и отображение токенов. |
| `translator.py` | Загрузка лексикона, инициализация, публичный API, split/dispatch/assembly. |

Конструктор также готовит морфологию pymorphy3, кэширует модель spaCy и поднимает таблицы поиска.

## 13.2. Инициализация состояния

При создании переводчика выполняются шаги:

1. Загрузить лексикон (JSON или SQLite).
2. Разложить секции в поля (`verbs`, `nouns`, `particles`, `prepositions`...).
3. Нормализовать `ё→е` в ключевых словарях.
4. Создать <span class="code">pymorphy3.MorphAnalyzer()</span>.
5. Подготовить производные таблицы (например, neuter-формы относительных прилагательных).
6. При <span class="code">use_spacy=True</span> лениво загрузить spaCy-модель (с кэшем `_NLP_CACHE`).

```python
self.morph = pymorphy3.MorphAnalyzer()
...
if use_spacy:
    try:
        import spacy
    except ImportError as exc:
        raise RuntimeError(...)
    self.nlp = _NLP_CACHE.get(spacy_model)
    if self.nlp is None:
        self.nlp = spacy.load(spacy_model)
        _NLP_CACHE[spacy_model] = self.nlp
```

Кэш важен: тесты и повторные переводы в одном процессе не должны загружать модель заново.

## 13.3. Публичный API

Публичная поверхность небольшая:

| Метод | Что делает |
|---|---|
| `translate(text, preserve_punctuation=False)` | Перевод текста (может содержать несколько предложений). |
| `translate_markdown(text)` | Перевод Markdown через `rusit.markdown.translate_markdown()`. |
| `imperative_of(infinitive)` | Получить императивную форму для инфинитива. |
| `set_register(register)` | Установить регистр (`formal`, `neutral`, `colloquial`). |
| `_particle(key, default)` | Взять служебную частицу из лексикона с fallback. |

Пример прямого API:

```python
from rusit import RusitTranslator

tr = RusitTranslator(use_spacy=False)
print(tr.translate("Мы будем строить дом.", preserve_punctuation=True))
```

Фактический вывод (проверено):

```text
мы буд строи дом.
```

Обратите внимание: по умолчанию <span class="code">preserve_punctuation=False</span>, а CLI и Markdown-режим передают <span class="code">True</span>.

## 13.4. translate(): разбиение на предложения

Метод <span class="code">translate()</span> — оркестратор:

```python
def translate(self, text: str, preserve_punctuation: bool = False) -> str:
    if not text or not text.strip():
        return ""
    sentences = self._split_sentences(text)
    results = []
    for s in sentences:
        if s.strip():
            r = self._translate_sentence(
                s, preserve_punctuation=preserve_punctuation
            ).strip()
            if r:
                results.append(r)
    return " ".join(results)
```

Разбиение предложений простое, regex по `. ! ?` + пробел:

```python
def _split_sentences(self, text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x]
```

Это практичное решение для текущих задач, но не полноценный sentence splitter для всех языковых краевых случаев.

## 13.5. _translate_sentence(): подготовка

На уровне предложения переводчик:

1. токенизирует текст;
2. определяет защищённые токены (собственные имена с заглавной буквы в середине предложения или в начале перед другим именем);
3. строит spaCy-разбор и соответствие токенов (если spaCy включён);
4. определяет наличие императива;
5. прогоняет токены через dispatch по типам.

Фрагмент логики собственных имён (сохранение заглавного написания, например «Куликова Ольга Николаевна»):

```python
if i > 0 or (i == 0 and len(raw_words) > 1 and raw_words[1][:1].isupper()):
    protected[raw_words[i].lower().replace("ё", "е")] = word
```

Это прагматическая эвристика: она помогает не «ломать» имена, но не заменяет полноценный NER.

## 13.6. Dispatch по токенам

Центральный цикл предложения обходит токены и выбирает обработчик. Упрощённо логика такая:

```text
token
  -> пунктуация? сохранить/пропустить
  -> служебная частица/союз/предлог? вывести каноническую форму
  -> имя собственное? вывести исходную форму
  -> глагол? VerbsMixin
  -> существительное/прилагательное/местоимение? NominalsMixin
  -> наречие/числительное/прочее? соответствующий обработчик
  -> неизвестное? пропустить как есть
```

Порядок важен: например, частицы и предлоги должны перехватываться до общего морфологического fallback, иначе они будут обработаны не в той роли.

В коде dispatch опирается на pymorphy3-теги (`VERB`, `NOUN`, `ADJF`, `ADVB`, `NUMR`, `NPRO` и т. д.), на словари лексикона и на spaCy-подсказки.

## 13.7. Сборка результата

После получения списка выходных токенов переводчик:

- склеивает частицы и слова в строку;
- при <span class="code">preserve_punctuation=True</span> приклеивает пунктуацию к предыдущему токену;
- сохраняет пробелы вокруг тире по исходному оформлению;
- убирает лишние пробелы.

Именно поэтому CLI даёт аккуратный текст, пригодный для файлов и Markdown.

Пример с пунктуацией:

```bash
python3 -m rusit.cli translate --no-spacy "Город стал тихим."
```

Фактический вывод:

```text
город кон ста с тихо.
```

## 13.8. Важные инварианты реализации

| Инвариант | Последствие |
|---|---|
| pymorphy3 — обязательный морфологический backend | Без него переводчик не инициализируется. |
| spaCy опционален на уровне кода, но включён по умолчанию | Для дефолтного режима нужна установленная модель. |
| Лексикон нормализует `ё→е` | Ввод с `ё` и `е` должен находить одну статью. |
| Неизвестные слова не должны ломать перевод | Текст проходит, даже если покрытие словаря неполное. |
| Пунктуация в API по умолчанию выключена | В тестах и интеграциях нужно явно выбирать режим. |

## 13.9. Как отлаживать конвейер

Практический порядок отладки:

1. Воспроизвести проблему одной командой `translate --no-spacy`.
2. Посмотреть `explain` (для порядка частиц) и `validate`.
3. Определить слой: токенизация, выбор лексемы, морфология, синтаксическая эвристика, сборка.
4. Найти соответствующий mixin.
5. Добавить/обновить тест.

```bash
python3 -m rusit.cli translate --no-spacy "Дом был построен рабочими."
python3 -m rusit.cli explain "дом был кон строи би рабочий"
```

Фактический перевод:

```text
дом был кон строи би рабочий.
```

Фактический `explain` (фрагмент структуры): токены `был` и `кон` размечены как частицы с зонами 1 и 4, `би` — частица зоны 4/маркер пассивного агента в контексте грамматики, `рабочий` — лексема.

## Упражнения

1. Найдите в <span class="code">translator.py</span> метод <span class="code">_split_sentences()</span>. Какие символы считаются концом предложения?
2. Почему <span class="code">pymorphy3</span> создаётся в конструкторе, а spaCy кэшируется в <span class="code">_NLP_CACHE</span>?
3. Проследите путь строки `Мы будем строить дом.` через `translate()` и `_translate_sentence()`.
4. Воспроизведите перевод с <span class="code">preserve_punctuation=True</span> и без него в Python REPL.
5. Назовите mixin, в который вы пойдёте отлаживать: (а) неправильную форму пассива, (б) лишний маркер `много`, (в) потерю тире.
