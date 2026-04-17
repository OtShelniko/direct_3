---
name: yandex-direct-keyword-ops
description: Автоматизируй сбор, объединение, кластеризацию и отбор ключевых слов для Яндекс Директ на базе Yandex Wordstat и Yandex Webmaster, включая импорт файлов семантики, первичный предпросмотр данных и итеративное улучшение выдачи по фидбеку кампаний.
---

# Yandex Direct Keyword Ops

Используй этот навык для повторяемой работы с семантикой под Яндекс Директ.

## Выполни базовый workflow

1. Проверь наличие seed-ключей (файл txt/csv/tsv).
2. Выполни предпросмотр импортируемых файлов перед анализом.
3. Собери кандидатов из Wordstat и Webmaster.
4. Нормализуй фразы, убери дубли, подготовь scoring.
5. Отранжируй и верни TOP-N с метаданными источника.
6. После кампании обнови веса по фидбеку (рекурсивный цикл).

## Формат входного фидбека

JSONL-строки вида:

```json
{"keyword":"купить окна","clicks":100,"conversions":8,"revenue":24000,"label":"good"}
```

Где `label=good` означает положительный сигнал, влияющий на следующий проход отбора.

## Минимальные команды

```bash
python -m keyword_system.cli --import-file data/queries.csv
python -m keyword_system.cli --seed-file data/seeds.txt --top-n 100
python -m keyword_system.cli --learn --feedback-file data/feedback.jsonl
```
