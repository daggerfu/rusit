# РУСИТ: учебник языка (часть I)

Проект Skribisto с первой частью книги о языке РУСИТ 5.3.1.

## Сборка

```bash
skribisto doctor
skribisto --project book check
skribisto --project book plan --sync
skribisto --project book build
```

Результат: `book/out/rusit-part1.html` и `book/out/rusit-part1.pdf`.

Источник истины по языку — корневой `RUSIT_5.3.1.md` и тесты репозитория `rusit`.
