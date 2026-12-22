"""Benchmark results: read-only serve of benchmarks/results.json
(created by the benchmark team). Pending shape until it exists."""
import json
import logging

from fastapi import APIRouter

import config

logger = logging.getLogger("bhashaguard.benchmark")
router = APIRouter(prefix="/api/benchmark", tags=["benchmark"])


@router.get("/results")
def benchmark_results():
    path = config.benchmark_results_path()
    if not path.exists():
        return {"status": "pending",
                "message": "Benchmark results are not available yet; "
                           "run benchmarks/evaluate.py to generate "
                           "benchmarks/results.json.",
                "results": None}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        logger.warning("Benchmark results unreadable: %s", exc)
        return {"status": "error",
                "message": f"benchmarks/results.json could not be "
                           f"read: {exc}",
                "results": None}
