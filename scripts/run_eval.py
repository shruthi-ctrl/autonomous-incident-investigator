
"""Resumable ACII evaluation with checkpointing and rate-limit handling."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import load_settings
from app.evaluation.runner import _safe_run, summarize
from app.services.llm import build_provider
from app.services.usage import prices_from_env


RATE_LIMIT_ERRORS = {
    "TooManyRequests",
    "ResourceExhausted",
    "RateLimitError",
}

TRANSIENT_ERRORS = {
    "ServiceUnavailable",
    "DeadlineExceeded",
    "TimeoutError",
    "APITimeoutError",
    "APIConnectionError",
    "InternalServerError",
}


def parse_args():

    parser = argparse.ArgumentParser(
        description="Resumable ACII benchmark"
    )

    parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm live API usage",
    )

    parser.add_argument(
        "--resume",
        type=Path,
        default=None,
        help="Resume from an existing results file",
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=15,
        help="Delay between evaluation runs",
    )

    parser.add_argument(
        "--retries",
        type=int,
        default=2,
        help="Retries for transient failures",
    )

    parser.add_argument(
        "--max-runs",
        type=int,
        default=0,
        help="Maximum new evaluation runs; zero means unlimited",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect pending evaluations without API calls",
    )

    args = parser.parse_args()

    if args.delay < 0:
        parser.error("--delay must be nonnegative")

    if args.retries < 0:
        parser.error("--retries must be nonnegative")

    if args.max_runs < 0:
        parser.error("--max-runs must be nonnegative")

    return args


def is_finished(result):

    return (
        result.get("completed") is True
        and result.get("status") in {
            "completed",
            "insufficient_evidence",
        }
    )


def save_checkpoint(path, results, meta):

    rows = list(results.values())

    agents = [
        row for row in rows
        if row["mode"] == "agent"
    ]

    baselines = [
        row for row in rows
        if row["mode"] == "baseline"
    ]

    price = prices_from_env()

    completed = sum(
        is_finished(row)
        for row in rows
    )

    data = {
        "meta": {
            **meta,
            "updated_at": time.strftime(
                "%Y-%m-%dT%H:%M:%S"
            ),
        },

        "progress": {
            "completed_runs": completed,
            "total_runs": meta["total_runs"],
            "remaining_runs": (
                meta["total_runs"] - completed
            ),
        },

        "agent": summarize(agents, price),

        "baseline": summarize(baselines, price),

        "completed_only": {
            "agent": summarize(
                [
                    row for row in agents
                    if is_finished(row)
                ],
                price,
            ),

            "baseline": summarize(
                [
                    row for row in baselines
                    if is_finished(row)
                ],
                price,
            ),
        },

        "per_incident": rows,
    }

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8",
    )

    temporary.replace(path)

    return data


def main():

    args = parse_args()

    settings = load_settings()

    incidents_path = (
        ROOT
        / "evaluation-datasets"
        / "incidents.json"
    )

    repos_root = ROOT / "demo-repositories"

    incidents = json.loads(
        incidents_path.read_text(
            encoding="utf-8"
        )
    )

    total_runs = len(incidents) * 2

    output_dir = ROOT / "evaluation-results"

    output_dir.mkdir(exist_ok=True)

    results = {}

    if args.resume:

        source = args.resume.resolve()

        if not source.is_file():
            sys.exit(
                f"Resume file not found: {source}"
            )

        previous = json.loads(
            source.read_text(encoding="utf-8")
        )

        for row in previous.get(
            "per_incident", []
        ):

            key = (
                row["id"],
                row["mode"],
            )

            results[key] = row

        previous_meta = previous.get("meta", {})

        if source.name.endswith("-resumable.json"):
            output_path = source
        else:
            output_path = source.with_name(
                source.stem + "-resumable.json"
            )

        if output_path.exists() and output_path != source:

            checkpoint = json.loads(
                output_path.read_text(
                    encoding="utf-8"
                )
            )

            for row in checkpoint.get(
                "per_incident", []
            ):

                results[
                    (row["id"], row["mode"])
                ] = row

            previous_meta = checkpoint.get(
                "meta", previous_meta
            )

    else:

        previous_meta = {}

        output_path = output_dir / (
            "results-"
            + time.strftime("%Y%m%d-%H%M%S")
            + "-resumable.json"
        )

    expected_keys = {
        (incident["id"], mode)
        for incident in incidents
        for mode in ("agent", "baseline")
    }

    results = {
        key: value
        for key, value in results.items()
        if key in expected_keys
    }

    completed = sum(
        is_finished(row)
        for row in results.values()
    )

    print(f"Total runs: {total_runs}")

    print(
        f"Previously completed: {completed}"
    )

    print(
        f"Pending runs: {total_runs - completed}"
    )

    print(f"Checkpoint: {output_path}")

    if args.dry_run:

        print(
            "Dry run complete. No API calls made."
        )

        return

    if not args.yes:

        sys.exit(
            "Live API usage requires --yes."
        )

    if settings.llm_provider not in (
        "openai",
        "gemini",
    ):

        sys.exit(
            "Configure a live LLM provider first."
        )

    provider = settings.llm_provider

    model = (
        os.getenv("GEMINI_MODEL")
        if provider == "gemini"
        else os.getenv("OPENAI_MODEL")
    )

    if (
        previous_meta.get("provider")
        and previous_meta["provider"] != provider
    ):

        sys.exit(
            "Provider mismatch. Use the original "
            "provider for a fair comparison."
        )

    if (
        previous_meta.get("model")
        and previous_meta["model"] != model
    ):

        sys.exit(
            "Model mismatch. Use the original "
            "model for a fair comparison."
        )

    if (
        previous_meta.get("max_iterations") is not None
        and previous_meta["max_iterations"]
        != settings.max_iterations
    ):

        sys.exit(
            "Iteration settings differ from "
            "the original benchmark."
        )

    llm = build_provider(
        provider,
        dict(os.environ),
    )

    meta = {
        **previous_meta,

        "provider": provider,

        "model": model,

        "max_iterations":
            settings.max_iterations,

        "total_runs": total_runs,

        "run_at": previous_meta.get(
            "run_at",
            time.strftime("%Y-%m-%dT%H:%M:%S"),
        ),
    }

    new_runs = 0

    save_checkpoint(
        output_path,
        results,
        meta,
    )

    try:

        for incident in incidents:

            for mode in ("agent", "baseline"):

                key = (
                    incident["id"],
                    mode,
                )

                existing = results.get(key, {})

                if is_finished(existing):

                    print(
                        f"SKIP {key[0]} {mode}: "
                        "already completed",
                        flush=True,
                    )

                    continue

                if (
                    args.max_runs
                    and new_runs >= args.max_runs
                ):

                    print(
                        "Session run limit reached."
                    )

                    return

                print(
                    f"RUN {key[0]} {mode}",
                    flush=True,
                )

                for attempt in range(
                    args.retries + 1
                ):

                    result = _safe_run(
                        mode,
                        llm,
                        incident,
                        repos_root,
                        settings,
                    )

                    results[key] = result

                    save_checkpoint(
                        output_path,
                        results,
                        meta,
                    )

                    error = result.get(
                        "error_type"
                    )

                    print(
                        f"Status: {result['status']}",
                        flush=True,
                    )

                    if error in RATE_LIMIT_ERRORS:

                        print(
                            "\nAPI rate limit reached."
                        )

                        print(
                            "Progress saved. Check "
                            "your quota before resuming."
                        )

                        return

                    if (
                        error in TRANSIENT_ERRORS
                        and attempt < args.retries
                    ):

                        wait = min(
                            120,
                            15 * (2 ** attempt),
                        )

                        print(
                            f"Retrying in {wait}s..."
                        )

                        time.sleep(wait)

                        continue

                    break

                new_runs += 1

                if args.delay:

                    time.sleep(args.delay)

    except KeyboardInterrupt:

        print(
            "\nStopped by user. "
            "Completed results preserved."
        )

    finally:

        final = save_checkpoint(
            output_path,
            results,
            meta,
        )

        print(
            json.dumps(
                final["progress"],
                indent=2,
            )
        )

        print(
            json.dumps(
                {
                    "agent": final["agent"],
                    "baseline": final["baseline"],
                },
                indent=2,
            )
        )

        print(f"Saved: {output_path}")


if __name__ == "__main__":
    main()
