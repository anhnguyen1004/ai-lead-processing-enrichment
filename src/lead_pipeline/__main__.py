"""Command line entry point: ``python -m lead_pipeline [--input FILE] [--retry-failed]``."""

import argparse
import json
from pathlib import Path

from lead_pipeline.config import REPO_ROOT, load_config
from lead_pipeline.pipeline import run_pipeline


def main() -> None:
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


if __name__ == "__main__":
    main()
