# Обзор репозитория и точка входа

<div class="callout">
<p><strong>Цель главы.</strong> Показать, из каких частей состоит репозиторий <span class="code">rusit</span>, как установить зависимости и как запустить CLI. Эта глава — карта проекта: детали алгоритмов разбираются в главах 11–15.</p>
</div>

## 10.1. Что находится в репозитории

Репозиторий совмещает три слоя: норму языка, исполняемую реализацию и материалы для проверки. Нормативное описание лежит в <span class="code">RUSIT_5.3.1.md</span>. Исполняемый код — в пакете <span class="code">rusit/</span>. Проверка поведения — в <span class="code">tests/</span>. Корневой <span class="code">rusit_lexicon.json</span> — единственный источник словарных данных.

| Путь | Роль |
|---|---|
| `RUSIT_5.3.1.md` | Нормативная спецификация языка (источник истины для правил). |
| `rusit_lexicon.json` | Единый JSON-лексикон: глаголы, существительные, частицы, предлоги и др. |
| `rusit/` | Пакет Python: токенизатор, переводчик, валидатор, CLI, Markdown, БД, корпус. |
| `tests/` | Pytest-набор (291 тест): исполняемая спецификация текущего поведения. |
| `tools/` | Вспомогательные скрипты (пакетный перевод книг, проверка качества). |
| `books/`, `books_rusit/` | Исходные тексты и их rule-based переводы (материал для корпуса). |
| `book/` | Skribisto-проект этой книги. |
| `AGENTS.md` | Соглашения для работы в репозитории. |
| `pyproject.toml` | Метаданные пакета, зависимости, точка входа console script. |

<div class="callout spec">
<p><strong>По спецификации / по реализации.</strong> Спецификация описывает язык РУСИТ 5.3.1. Код и тесты описывают то, что реализация делает сейчас. При расхождении книга фиксирует обе стороны.</p>
</div>

## 10.2. Зависимости и установка

Метаданные проекта объявлены в <span class="code">pyproject.toml</span>. Имя пакета — <span class="code">rusit</span>, версия — <span class="code">5.3.1</span> (синхронизирована с ревизией спецификации). Требуется Python ≥ 3.10.

```toml
[project]
name = "rusit"
version = "5.3.1"
requires-python = ">=3.10"
dependencies = [
  "pymorphy3>=1.0",
  "spacy>=3.7",
]
```

Базовая установка для разработки:

```bash
python3 -m pip install -e . pytest
python3 -m spacy download ru_core_news_sm
```

Первая команда ставит пакет в editable-режиме и runtime-зависимости. Вторая ставит pytest (он нужен только для тестов). Третья скачивает русскую модель spaCy. Без модели spaCy CLI по умолчанию не сможет загрузить NLP-пайплайн, но переводчик можно запустить с флагом <span class="code">--no-spacy</span>.

<div class="callout trap">
<p><strong>Ловушка окружения.</strong> В системе может не быть команды <span class="code">python</span> — используйте <span class="code">python3</span>. Также все команды следует запускать из корня репозитория: путь к лексикону по умолчанию относительный (<span class="code">rusit_lexicon.json</span>).</p>
</div>

## 10.3. Точка входа: console script и модуль

В <span class="code">pyproject.toml</span> объявлена консольная команда:

```toml
[project.scripts]
rusit = "rusit.cli:main"
```

После установки пакета становится доступна команда <span class="code">rusit</span>. Но эквивалентный и всегда рабочий способ — запуск модуля из корня репозитория:

```bash
python3 -m rusit.cli --help
```

Функция <span class="code">main()</span> в <span class="code">rusit/cli.py</span> строит <span class="code">argparse</span>-парсер с подкомандами и возвращает код выхода. Точка входа модуля стандартная:

```python
if __name__ == "__main__":
    raise SystemExit(main())
```

## 10.4. Команды CLI

CLI предоставляет шесть групп команд: перевод, валидация, объяснение, корпус, лексикон и REPL.

| Команда | Назначение | Пример |
|---|---|---|
| `translate` | Перевод русского текста в РУСИТ | `python3 -m rusit.cli translate --no-spacy "Я читаю книгу."` |
| `validate` | Проверка РУСИТ-текста (зоны частиц, несовместимости) | `python3 -m rusit.cli validate "я не буд чита книга"` |
| `explain` | Токен-за-токеном разметка в JSON | `python3 -m rusit.cli explain "город кон ста тихо"` |
| `corpus demo` | Создать demo CSV-корпус | `python3 -m rusit.cli corpus demo /tmp/demo.csv` |
| `corpus score` | Оценить перевод на CSV-корпусе | `python3 -m rusit.cli corpus score /tmp/demo.csv` |
| `lexicon ...` | Операции с SQLite-лексиконом | `python3 -m rusit.cli lexicon init rusit.db` |
| `repl` / `echo` | Интерактивный построчный перевод | `python3 -m rusit.cli repl --no-spacy` |

Проверим базовый перевод (команда выполнена на текущей версии транслятора в этом окружении):

```bash
python3 -m rusit.cli translate --no-spacy "Я читаю книгу."
```

```text
я чити книга.
```

## 10.5. Команда translate: файлы, форматы, spaCy

Команда <span class="code">translate</span> принимает текст позиционным аргументом, из stdin или из файла. Важные опции:

| Опция | Значение |
|---|---|
| `-i`, `--input` | Читать вход из файла (`-` = stdin). |
| `-o`, `--output` | Записать результат в файл (`-` = stdout). |
| `--format auto|text|markdown` | Формат входа. `auto` распознаёт Markdown по расширению или содержимому. |
| `--markdown` | Сокращение для `--format markdown`. |
| `--db` | Путь к SQLite-базе лексикона вместо JSON. |
| `--spacy` / `--no-spacy` | Включить/выключить spaCy (по умолчанию включён). |
| `--spacy-model` | Имя модели spaCy (по умолчанию `ru_core_news_sm`). |

Поведение при файловом вводе важно: текст переводится **построчно**, пустые строки сохраняются, пунктуация сохраняется. Это сделано для предсказуемой работы с книгами и Markdown.

```bash
python3 -m rusit.cli translate --no-spacy -i input.txt -o output.txt
```

Для Markdown CLI использует эвристику <span class="code">looks_like_markdown()</span> и/или расширение файла (`.md`, `.markdown`, `.mdown`, `.mkd`, `.mdx`). В Markdown-режиме вызывается <span class="code">translator.translate_markdown()</span>, который маскирует разметку и переводит только текст (см. главу 12).

## 10.6. Другие команды: validate, explain, corpus, lexicon, repl

**validate** читает РУСИТ-текст и возвращает JSON с полями <span class="code">ok</span>, <span class="code">errors</span>, <span class="code">warnings</span>:

```bash
python3 -m rusit.cli validate "город кон ста тихо"
```

```json
{
  "ok": true,
  "errors": [],
  "warnings": []
}
```

**explain** возвращает JSON-массив токенов с типами (<span class="code">particle</span>, <span class="code">relational</span>, <span class="code">lexeme</span>, <span class="code">punctuation</span>), зоной и признаком граничной частицы. Это диагностический инструмент, а не полный синтаксический разбор.

**corpus demo** создаёт CSV с колонками <span class="code">ru,rusit</span> из встроенного демо-набора (5 пар). **corpus score** прогоняет переводчик по CSV и считает <span class="code">total</span>, <span class="code">exact</span>, <span class="code">valid</span>. Реальная проверка в этом окружении требует установленной модели spaCy или адаптации вызова; сама структура команды показана по коду.

**lexicon** работает с SQLite-базой: <span class="code">init</span> импортирует JSON, <span class="code">export</span> выгружает обратно, <span class="code">add/remove/list</span> редактируют статьи. Это удобный путь для локальных экспериментов, не ломая канонический JSON.

**repl** (алиас <span class="code">echo</span>) читает строки и печатает перевод построчно; выход — <span class="code">/exit</span>, <span class="code">/quit</span>, <span class="code">:q</span> или EOF.

## 10.7. Минимальный smoke-test после установки

После установки имеет смысл пройти короткий сценарий:

```bash
python3 -m rusit.cli --help
python3 -m rusit.cli translate --no-spacy "Я прочитал новую книгу моего друга."
python3 -m rusit.cli validate "я кон чити ново книга мой у друг."
python3 -m pytest tests -q
```

Ожидаемый перевод (проверено на текущей версии в этом окружении):

```text
я кон чити ново книга мой у друг.
```

Полный набор тестов занимает около 35 секунд, потому что фикстуры создают <span class="code">pymorphy3.MorphAnalyzer()</span>. Если тесты зелёные, базовая установка рабочая.

## Упражнения

1. Запустите <span class="code">python3 -m rusit.cli --help</span> и перечислите все подкоманды. Какая команда имеет алиас?
2. Переведите строку `Город стал тихим.` с флагом <span class="code">--no-spacy</span> и проверьте результат через <span class="code">validate</span>. Сохраните оба вывода.
3. Объясните, почему команда <span class="code">translate</span> по умолчанию сохраняет пунктуацию, а API <span class="code">RusitTranslator.translate()</span> — нет. Где это видно в коде/документации?
4. Создайте demo-корпус командой <span class="code">corpus demo</span> и откройте CSV. Какие колонки в нём есть?
5. Найдите в <span class="code">pyproject.toml</span> версию пакета и сравните её с заголовком <span class="code">RUSIT_5.3.1.md</span>. Почему они должны совпадать?
