"""Command line entry point: ``python -m lead_pipeline [--input FILE] [--retry-failed]``."""

import argparse
import json
import sys
from pathlib import Path

from lead_pipeline.config import REPO_ROOT, ConfigError, load_config
from lead_pipeline.ingest import IngestError
from lead_pipeline.pipeline import run_pipeline


def _run() -> None:
    cfg = load_config()
    parser = argparse.ArgumentParser(prog="lead_pipeline", description=__doc__)
    parser.add_argument("--input", type=Path, default=REPO_ROOT / cfg["io"]["input_path"])
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="call the AI again for previously failed results, up to ai.max_retry_runs",
    )
    args = parser.parse_args()
    output_dir = args.output_dir or (REPO_ROOT / cfg["io"]["output_path"]).parent
    summary = run_pipeline(args.input, cfg, output_dir, retry_failed=args.retry_failed)
    print(json.dumps(summary, indent=2))


def main() -> None:
    # Input and setup problems are for the operator to fix; anything else is a bug and keeps
    # its traceback.
    try:
        _run()
    except (ConfigError, IngestError) as exc:
        sys.exit(f"error: {exc}")


if __name__ == "__main__":
    main()
