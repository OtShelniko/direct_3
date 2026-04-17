from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
import re

from .config import settings
from .importer import load_seed_keywords
from .selector import Candidate
from .wordstat_client import WordstatClient, WordstatClientError
from .webmaster_client import WebmasterClient, WebmasterClientError
from .learner import load_weights


BLACKLIST_TERMS = {
    "вакансии",
    "работа",
    "скачать",
    "торрент",
    "бесплатно",
    "форум",
    "википедия",
}


def run_pipeline(
    seed_file: str,
    top_n: int = 100,
    demo_mode: bool = False,
    debug_output: bool = False,
    output_dir: str = "output",
    custom_wordstat_only: bool | None = None,
) -> list[dict]:
    logger = logging.getLogger(__name__)
    custom_only = settings.custom_wordstat_only if custom_wordstat_only is None else custom_wordstat_only

    logger.info(
        "pipeline.start seed_file=%s top_n=%s demo_mode=%s debug_output=%s output_dir=%s custom_wordstat_only=%s",
        seed_file,
        top_n,
        demo_mode,
        debug_output,
        output_dir,
        custom_only,
    )

    seeds = load_seed_keywords(seed_file)
    if not seeds:
        raise RuntimeError(f"No seed keywords found in file: {seed_file}")
    logger.info("pipeline.seeds_loaded count=%s", len(seeds))

    w = load_weights(settings.model_state_path)

    wordstat = WordstatClient(
        endpoint=settings.wordstat_endpoint,
        folder_id=settings.wordstat_folder_id,
        api_key=settings.yandex_api_key,
        timeout_sec=settings.wordstat_timeout_sec,
        retry_attempts=settings.retry_attempts,
        retry_base_delay_sec=settings.retry_base_delay_sec,
        request_mode=settings.wordstat_request_mode,
        request_template_json=settings.wordstat_request_template_json,
        response_items_path=settings.wordstat_response_items_path,
        demo_mode=demo_mode,
        logger=logger,
    )

    try:
        ws_rows = wordstat.collect(seeds)
        logger.info("pipeline.wordstat_collected count=%s", len(ws_rows))
    except WordstatClientError:
        logger.exception("pipeline.wordstat_failed")
        raise

    wm_rows = []
    if not custom_only and settings.webmaster_enabled(custom_wordstat_only=False):
        webmaster = WebmasterClient(
            oauth_token=settings.oauth_token,
            user_login=settings.user_login,
            api_url=settings.webmaster_api_url,
            host_id=settings.webmaster_host_id,
            user_id=settings.webmaster_user_id,
            timeout_sec=settings.webmaster_timeout_sec,
            retry_attempts=settings.retry_attempts,
            retry_base_delay_sec=settings.retry_base_delay_sec,
            demo_mode=demo_mode,
            logger=logger,
        )
        try:
            wm_rows = webmaster.collect(seeds)
            logger.info("pipeline.webmaster_collected count=%s", len(wm_rows))
        except WebmasterClientError:
            logger.exception("pipeline.webmaster_failed")
            raise
    else:
        logger.info("pipeline.webmaster_skipped custom_wordstat_only=%s", custom_only)

    candidates: list[Candidate] = []
    candidates.extend(
        Candidate(keyword=row.phrase, source="wordstat", impressions=row.impressions)
        for row in ws_rows
    )
    candidates.extend(
        Candidate(keyword=row.query, source="webmaster", clicks=row.clicks, ctr=row.ctr)
        for row in wm_rows
    )

    merged_rows = _prepare_merged_rows(candidates, weights=w)
    shortlist_rows = [row for row in merged_rows if not _has_blacklisted_term(row["keyword"])]
    shortlist_rows.sort(key=lambda x: x["score"], reverse=True)
    shortlist_rows = shortlist_rows[:top_n]

    if not shortlist_rows:
        raise RuntimeError("No shortlisted keywords after cleaning/blacklist filters.")

    if debug_output:
        _write_debug_outputs(
            output_dir=output_dir,
            raw_wordstat=wordstat.last_raw_responses,
            merged_rows=merged_rows,
            shortlist_rows=shortlist_rows,
        )

    logger.info(
        "pipeline.completed merged=%s shortlisted=%s output_written=%s",
        len(merged_rows),
        len(shortlist_rows),
        debug_output,
    )

    return shortlist_rows


def _prepare_merged_rows(candidates: list[Candidate], weights) -> list[dict]:
    grouped: dict[tuple[str, str], dict] = {}

    for c in candidates:
        normalized = _normalize_keyword(c.keyword)
        if not _is_valid_keyword(normalized):
            continue

        key = (normalized, c.source)
        if key not in grouped:
            grouped[key] = {
                "keyword": normalized,
                "source": c.source,
                "impressions": 0,
                "clicks": 0,
                "ctr_sum": 0.0,
                "ctr_count": 0,
                "notes": "",
            }

        row = grouped[key]
        row["impressions"] += max(0, int(c.impressions or 0))
        row["clicks"] += max(0, int(c.clicks or 0))
        ctr = float(c.ctr or 0.0)
        if ctr > 0:
            row["ctr_sum"] += ctr
            row["ctr_count"] += 1

    merged: list[dict] = []
    for row in grouped.values():
        ctr = row["ctr_sum"] / row["ctr_count"] if row["ctr_count"] else 0.0
        candidate = Candidate(
            keyword=row["keyword"],
            source=row["source"],
            impressions=row["impressions"],
            clicks=row["clicks"],
            ctr=ctr,
        )
        score = (
            candidate.impressions * weights.w_impressions
            + candidate.clicks * 100 * weights.w_clicks
            + candidate.ctr * 1000 * weights.w_ctr
        )
        notes = "ok"
        if _has_blacklisted_term(candidate.keyword):
            notes = "blacklist_match"

        merged.append(
            {
                "keyword": candidate.keyword,
                "source": candidate.source,
                "impressions": candidate.impressions,
                "clicks": candidate.clicks,
                "ctr": round(candidate.ctr, 6),
                "score": round(score, 4),
                "notes": notes,
            }
        )

    merged.sort(key=lambda x: x["score"], reverse=True)
    return merged


def _normalize_keyword(value: str) -> str:
    text = (value or "").strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = text.replace("\x00", "").strip()
    return text


def _is_valid_keyword(value: str) -> bool:
    if not value:
        return False
    if len(value) < 2:
        return False
    if not re.search(r"[a-zа-я0-9]", value, flags=re.IGNORECASE):
        return False
    return True


def _has_blacklisted_term(keyword: str) -> bool:
    kw = keyword.lower()
    return any(term in kw for term in BLACKLIST_TERMS)


def _write_debug_outputs(
    output_dir: str,
    raw_wordstat: list[dict],
    merged_rows: list[dict],
    shortlist_rows: list[dict],
) -> None:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    (out / "raw_wordstat.json").write_text(
        json.dumps(raw_wordstat, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    fields = ["keyword", "source", "impressions", "clicks", "ctr", "score", "notes"]
    _write_csv(out / "merged_keywords.csv", merged_rows, fields)
    _write_csv(out / "shortlisted_keywords.csv", shortlist_rows, fields)


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fields})
