# Лексикон и модель данных

<div class="callout">
<p><strong>Цель главы.</strong> Разобрать, как устроен <span class="code">rusit_lexicon.json</span>, как он загружается в <span class="code">RusitTranslator</span>, какие секции реально используются и как устроена SQLite-альтернатива.</p>
</div>

## 11.1. Лексикон как источник истины

РУСИТ намеренно держит лексику в данных, а не в коде. Это означает: чтобы добавить новое слово, обычно нужно изменить лексикон, а не писать специальный `if`. Код отвечает за грамматическую механику; лексикон отвечает за канонические формы.

Корневой файл <span class="code">rusit_lexicon.json</span> — **единственный** канонический JSON-лексикон. Внутри пакета его копии нет. По умолчанию <span class="code">RusitTranslator</span> открывает именно относительный путь <span class="code">rusit_lexicon.json</span>, поэтому команды нужно запускать из корня репозитория (или передать явный путь).

<div class="rule">
<span class="rule-title">ПРАВИЛО КОДА</span> Не дублируйте лексикон внутри <span class="code">rusit/</span>. Источник истины — корневой <span class="code">rusit_lexicon.json</span>; SQLite-база — производное/рабочее представление. <span class="rule-ref">AGENTS.md</span>
</div>

## 11.2. Структура JSON

Лексикон — JSON-объект. В начале идёт секция <span class="code">meta</span>, затем словарные секции. Два типа значений:

- **dict-секции** (`"ключ": "значение"`) — отображение русской формы/леммы в каноническую форму РУСИТ.
- **set-секции** (список строк) — наборы флагов/классов (например, телические глаголы или относительные прилагательные).

Фрагмент реальной структуры (сокращённо):

```json
{
  "meta": {
    "version": "5.3.1",
    "revision": "2026-04-20"
  },
  "verbs": {
    "говорить": "говори",
    "читать": "чити"
  },
  "telic_verbs": ["дать", "построить", "сделать"]
}
```

Важно: секция <span class="code">meta</span> хранит версию спецификации. При изменении ревизии языка версию в <span class="code">meta</span> и в <span class="code">pyproject.toml</span> нужно держать согласованной.

## 11.3. Основные секции

| Секция | Тип | Назначение |
|---|---|---|
| `meta` | объект | Версия/ревизия лексикона. |
| `verbs` | dict | Русский глагол → каноническая лексема (`читать` → `чити`). |
| `aspect_verbs` | dict | Видовые соответствия/особые пары. |
| `telic_verbs` | set | Глаголы, для которых важна граница/теличность. |
| `nouns` | dict | Существительное → каноническая форма. |
| `pronouns` | dict | Местоимения. |
| `qualifiers` | dict | Качественные прилагательные/квалификаторы. |
| `relative_adjectives` | set | Относительные прилагательные (особая обработка). |
| `modal_predicates` | dict | Модальные предикаты (`можно`, `нужно`...). |
| `discourse_markers` | dict | Дискурсивные маркеры. |
| `relative_pronouns` | dict | Относительные местоимения/союзные слова. |
| `adverbs` | dict | Наречия. |
| `adverbs_blacklist` | set | Наречия/формы, которые не надо трактовать обычным путём. |
| `prepositions` | dict | Предлоги → реляционные слова РУСИТ. |
| `conjunctions` | dict | Союзы. |
| `particles` | dict | Служебные частицы РУСИТ (`не`, `был`, `буд`, `кон`...). |

Конкретный состав может расширяться, но код загрузки в <span class="code">RusitTranslator.__init__</span> явно читает перечисленные выше ключи.

## 11.4. Как лексикон загружается в RusitTranslator

Конструктор переводчика принимает путь к JSON или путь к SQLite-базе:

```python
def __init__(
    self,
    lexicon_path: str | Path = "rusit_lexicon.json",
    db_path: str | Path | None = None,
    use_spacy: bool = True,
    spacy_model: str = "ru_core_news_sm",
):
```

Приоритет прост: если передан <span class="code">db_path</span>, лексикон загружается из SQLite через <span class="code">rusit.db.load_lexicon()</span>; иначе читается JSON. После загрузки секции раскладываются в поля объекта (<span class="code">self.verbs</span>, <span class="code">self.nouns</span>, <span class="code">self.particles</span> и т. д.).

Далее выполняется нормализация <span class="code">ё → е</span> для ключей/значений, где это важно для поиска:

```python
self.verbs = {
    k.lower().replace("ё", "е"): v for k, v in self.verbs.items()
}
```

Это прямое следствие правила языка: <span class="code">ё</span> нормализуется в <span class="code">е</span> (§1.6 спецификации, правило реализации в `AGENTS.md`).

## 11.5. Нормализация и неизвестные слова

Нормализация происходит на двух уровнях. На уровне токенизатора текст приводится к нижнему регистру и `ё` заменяется на `е`. На уровне лексикона ключи также нормализуются при загрузке. Поэтому запись `ёлка` в данных и ввод `Ёлка` в тексте сходятся к одному ключу.

Неизвестные слова — нормальная ситуация. По соглашению проекта они проходят через переводчик **без изменения** (кроме нормализации токенизатора/регистра по общему потоку). Это позволяет переводить смешанные тексты, имена, редкие термины и не ломать вывод на каждом неизвестном токене.

```bash
python3 -m rusit.cli translate --no-spacy "Квантовый дракон читает книгу."
```

Фактический вывод (проверено на текущей версии):

```text
квантово дракон чити книга.
```

Здесь <span class="code">дракон</span> найден в лексиконе/морфологии и нормализован по правилам проекта, а поведение редких слов зависит от словаря и морфологии; главное — отсутствие падения и отсутствие «магических» исключений в коде.

## 11.6. SQLite-лексикон: rusit/db.py

Модуль <span class="code">rusit/db.py</span> даёт ту же структуру лексикона, но в SQLite. Схема:

```sql
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sections (
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('dict', 'set'))
);
CREATE TABLE IF NOT EXISTS entries (
    section TEXT NOT NULL REFERENCES sections(name),
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (section, key)
);
```

Класс <span class="code">LexiconDB</span> умеет:

- <span class="code">import_json()</span> / <span class="code">import_dict()</span> — загрузить JSON в БД, заменив содержимое;
- <span class="code">export_json()</span> — выгрузить обратно в JSON;
- <span class="code">load()</span> — собрать словарь той же структуры, что и JSON;
- <span class="code">add/get/remove/list/sections/entries()</span> — редактировать статьи.

Практический сценарий:

```bash
python3 -m rusit.cli lexicon init rusit.db rusit_lexicon.json
python3 -m rusit.cli lexicon list rusit.db
python3 -m rusit.cli lexicon add rusit.db nouns дракон дракон
python3 -m rusit.cli translate --no-spacy --db rusit.db "Дракон читает книгу."
```

Так можно экспериментировать с лексиконом, не трогая канонический JSON. Для переноса проверенного изменения его выгружают через <span class="code">lexicon export</span>.

## 11.7. Ограничения и практические правила

| Правило | Почему |
|---|---|
| Запускать из корня репозитория | По умолчанию лексикон ищется как `rusit_lexicon.json` в текущей директории. |
| Не править `ё` вручную как особый случай | Нормализация `ё→е` уже встроена в загрузку и токенизацию. |
| Предпочитать правку JSON для канонических изменений | SQLite удобен для локальных экспериментов; канон — JSON. |
| Не добавлять грамматические исключения в код | Неизвестные слова проходят как есть; особенности лексики — в данных. |
| Синхронизировать версию | `meta.version` в лексиконе и `version` в `pyproject.toml` должны соответствовать ревизии RUSIT. |

## Упражнения

1. Откройте <span class="code">rusit_lexicon.json</span> и найдите секции <span class="code">meta</span>, <span class="code">verbs</span>, <span class="code">particles</span>. Какой тип у каждой?
2. Найдите в коде <span class="code">RusitTranslator.__init__</span> место, где нормализуется `ё`. Какие секции нормализуются?
3. Создайте SQLite-базу из JSON и добавьте тестовую статью. Переведите предложение с <span class="code">--db</span>.
4. Объясните, почему неизвестные слова не должны приводить к исключению в переводчике.
5. Сравните подход «лексикон в данных» и «исключения в коде» с точки зрения тестируемости.
