# Yandex Direct Keyword Automation (Pragmatic MVP)

Текущий режим — **временный pragmatic mode** для быстрого рабочего прогона через ваш кастомный Wordstat endpoint (как в n8n), а не полный официальный Wordstat/Webmaster flow.

## MVP режим (основной)

Используется источник `custom wordstat endpoint` с кредами:

- `WORDSTAT_ENDPOINT`
- `WORDSTAT_FOLDER_ID`
- `YANDEX_API_KEY`

Авторизация:

```http
Authorization: Api-Key <YANDEX_API_KEY>
```

## Обязательные env для текущего MVP

```bash
export CUSTOM_WORDSTAT_ONLY=true
export WORDSTAT_ENDPOINT="https://..."
export WORDSTAT_FOLDER_ID="..."
export YANDEX_API_KEY="..."
```

## Опциональные env

```bash
export WORDSTAT_TIMEOUT_SEC=20
export YANDEX_HTTP_RETRY_ATTEMPTS=4
export YANDEX_HTTP_RETRY_BASE_DELAY_SEC=1.0

# если у endpoint нестандартная схема запроса/ответа
export WORDSTAT_REQUEST_TEMPLATE_JSON='{"folderId":"{folder_id}","text":"{query}"}'
export WORDSTAT_RESPONSE_ITEMS_PATH='data.items'
```

## Request schema (по умолчанию)

На каждый seed отправляется JSON:

```json
{
  "folder_id": "<WORDSTAT_FOLDER_ID>",
  "query": "<seed>"
}
```

Если endpoint ожидает другой payload, используйте `WORDSTAT_REQUEST_TEMPLATE_JSON`.

## Быстрый запуск MVP

```bash
python -m keyword_system.cli \
  --custom-wordstat-only \
  --seed-file data/seeds.txt \
  --top-n 30 \
  --debug-output \
  --output-dir output
```

## Где смотреть результаты

- `output/raw_wordstat.json`
- `output/merged_keywords.csv`
- `output/shortlisted_keywords.csv`

CSV поля:

- `keyword`
- `source`
- `impressions`
- `clicks`
- `ctr`
- `score`
- `notes`

## Demo режим (только для локального теста)

```bash
export ALLOW_DEMO_MODE=true
python -m keyword_system.cli --custom-wordstat-only --seed-file data/seeds.txt --demo-mode --debug-output
```

## Ограничения (осознанно)

- Без усложнения ranking/clustering/ML.
- Без обязательного OAuth-flow.
- Без обязательного Webmaster в custom-only режиме.
- Без MCP server development.
