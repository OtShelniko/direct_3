from __future__ import annotations

import argparse
import json
import logging

from .config import ConfigError, settings
from .importer import preview_file
from .learner import update_weights_from_feedback
from .pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Yandex Direct keyword automation")
    p.add_argument("--seed-file", help="Path to seed keyword file")
    p.add_argument("--import-file", help="Path to file for preview/import", default=None)
    p.add_argument("--top-n", type=int, default=100)
    p.add_argument("--learn", action="store_true")
    p.add_argument("--feedback-file", default="data/feedback.jsonl")
    p.add_argument(
        "--demo-mode",
        action="store_true",
        help="NON-PRODUCTION mode. Enables synthetic data only when ALLOW_DEMO_MODE=true",
    )
    p.add_argument(
        "--debug-output",
        action="store_true",
        help="Save raw/merged/shortlist output files for manual inspection",
    )
    p.add_argument(
        "--output-dir",
        default="output",
        help="Directory for debug output files (raw_wordstat.json, merged_keywords.csv, shortlisted_keywords.csv)",
    )
    p.add_argument(
        "--custom-wordstat-only",
        action="store_true",
        help="Use only custom WORDSTAT_ENDPOINT provider (ignore Webmaster source)",
    )
    return p


def _setup_logging() -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def main() -> None:
    _setup_logging()
    logger = logging.getLogger(__name__)
    args = build_parser().parse_args()

    custom_only = args.custom_wordstat_only or settings.custom_wordstat_only

    if args.import_file:
        preview = preview_file(args.import_file)
        print(json.dumps({"preview": preview}, ensure_ascii=False, indent=2))
        if not args.seed_file and not args.learn:
            return

    if args.learn:
        weights = update_weights_from_feedback(args.feedback_file, settings.model_state_path)
        print(json.dumps({"updated_weights": weights.__dict__}, ensure_ascii=False, indent=2))
        return

    if not args.seed_file:
        raise SystemExit("--seed-file is required unless --learn is used")

    try:
        settings.validate_for_run(demo_mode=args.demo_mode, custom_wordstat_only=custom_only)
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    if args.demo_mode:
        logger.warning("NON-PRODUCTION mode is enabled (--demo-mode).")

    result = run_pipeline(
        seed_file=args.seed_file,
        top_n=args.top_n,
        demo_mode=args.demo_mode,
        debug_output=args.debug_output,
        output_dir=args.output_dir,
        custom_wordstat_only=custom_only,
    )
    print(json.dumps({"keywords": result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
