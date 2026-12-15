"""Thread-safe TypeSafe Jev 1.14.0 System One client with content-addressed replay cache.

Never prints, logs, or persists TYPESAFE_API_KEY.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .vision import MAX_REQUEST_BYTES, PreparedImage

DEFAULT_MODEL = "jev-1.14.0"
INPUT_COST_PER_MILLION_USD = 0.042
OUTPUT_COST_PER_MILLION_USD = 0.0


@dataclass
class LedgerStats:
    """Per-run API telemetry and cost ledger."""

    calls: int = 0
    cache_hits: int = 0
    live_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    image_copies: int = 0
    distinct_images: int = 0
    api_latency_seconds: float = 0.0
    recorded_dates: set[str] = field(default_factory=set)

    @property
    def estimated_cost_usd(self) -> float:
        return (
            self.input_tokens * INPUT_COST_PER_MILLION_USD
            + self.output_tokens * OUTPUT_COST_PER_MILLION_USD
        ) / 1_000_000.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "cache_hits": self.cache_hits,
            "live_calls": self.live_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "image_copies": self.image_copies,
            "distinct_images": self.distinct_images,
            "api_latency_seconds": round(self.api_latency_seconds, 4),
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "recorded_dates": sorted(self.recorded_dates),
        }


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _count_asset_references(payload: Any, refs: Sequence[str]) -> int:
    if not refs:
        return 0
    ordered = sorted(refs, key=len, reverse=True)
    count = 0

    def walk(node: Any) -> None:
        nonlocal count
        if isinstance(node, str):
            i = 0
            n = len(node)
            while i < n:
                matched = False
                for ref in ordered:
                    if node.startswith(ref, i):
                        count += 1
                        i += len(ref)
                        matched = True
                        break
                if not matched:
                    i += 1
        elif isinstance(node, Mapping):
            for v in node.values():
                walk(v)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(payload)
    return count


def compute_request_key(
    model: str,
    state: Any,
    questions: Mapping[str, Any],
    assets: Mapping[str, PreparedImage],
) -> str:
    asset_hashes = {ref: img.sha256 for ref, img in sorted(assets.items())}
    blob = _canonical_json(
        {
            "model": model,
            "state": state,
            "questions": questions,
            "assets": asset_hashes,
        }
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class JevClient:
    """Thread-safe Jev 1.14.0 System One client supporting live inference and offline replay."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        cache_path: str | Path | None = None,
        mode: str = "auto",
        api_key: str | None = None,
        max_requests: int = 200,
    ) -> None:
        self.model = model
        self.mode = mode
        self.cache_path = Path(cache_path) if cache_path is not None else None
        self.max_requests = max_requests
        self._api_key = (api_key or os.environ.get("TYPESAFE_API_KEY", "")).strip()
        self._lock = threading.Lock()
        self._cache: dict[str, dict[str, Any]] = {}
        self._live_requests_sent = 0
        self._sdk_client: Any = None
        self._stats = LedgerStats()

        if self.cache_path is not None and self.cache_path.exists():
            self._load_cache(self.cache_path)

    def _load_cache(self, path: Path) -> None:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            self._cache[rec["key"]] = rec

    def _append_cache(self, rec: dict[str, Any]) -> None:
        if self.cache_path is None:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with self.cache_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")

    def _get_sdk_client(self) -> Any:
        if self._sdk_client is None:
            if not self._api_key:
                raise RuntimeError(
                    "TYPESAFE_API_KEY is required for live Jev inference (or pass --mode replay)."
                )
            import typesafe_sdk

            self._sdk_client = typesafe_sdk.TypeSafeClient(
                api_key=self._api_key,
                retry=typesafe_sdk.RetryPolicy(max_retries=3),
            )
        return self._sdk_client

    def reset_stats(self) -> LedgerStats:
        with self._lock:
            prev = self._stats
            self._stats = LedgerStats()
            return prev

    @property
    def stats(self) -> LedgerStats:
        return self._stats

    def close(self) -> None:
        if self._sdk_client is not None:
            try:
                self._sdk_client.close()
            except Exception:
                pass
            self._sdk_client = None

    def __enter__(self) -> JevClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def decide(
        self,
        *,
        state: Any,
        questions: Mapping[str, Mapping[str, Any]],
        assets: Mapping[str, PreparedImage] | None = None,
    ) -> dict[str, Any]:
        assets_map = dict(assets or {})
        refs = list(assets_map.keys())
        distinct_bytes = sum(len(img.data) for img in assets_map.values())
        if distinct_bytes > MAX_REQUEST_BYTES:
            raise ValueError(f"Asset payload ({distinct_bytes} B) exceeds Jev 32 MiB cap.")

        copies = _count_asset_references({"state": state, "questions": questions}, refs)
        if assets_map and copies == 0:
            raise ValueError("Supplied assets must be referenced in state or questions.")

        key = compute_request_key(self.model, state, questions, assets_map)

        if self.mode != "live":
            with self._lock:
                cached = self._cache.get(key)
            if cached is not None:
                resp_data = cached["response"]
                lat = float(cached.get("latency_seconds", 0.0))
                rec_date = str(cached.get("recorded_on", "2026-12-15"))
                usage = resp_data.get("usage") or {}
                with self._lock:
                    self._stats.calls += 1
                    self._stats.cache_hits += 1
                    self._stats.input_tokens += int(usage.get("input_tokens") or 0)
                    self._stats.output_tokens += int(usage.get("output_tokens") or 0)
                    self._stats.image_copies += copies
                    self._stats.distinct_images += len(assets_map)
                    self._stats.api_latency_seconds += lat
                    self._stats.recorded_dates.add(rec_date)
                return resp_data
            if self.mode == "replay":
                raise KeyError(
                    f"Replay cache miss for key {key[:16]}... "
                    "(use --mode live with TYPESAFE_API_KEY set to record)."
                )

        with self._lock:
            if self._live_requests_sent >= self.max_requests:
                raise RuntimeError(f"Live request budget exceeded ({self.max_requests}).")
            self._live_requests_sent += 1

        import typesafe_sdk

        sdk = self._get_sdk_client()
        sdk_assets = {ref: typesafe_sdk.Image(img.data) for ref, img in assets_map.items()}
        headers: dict[str, str] = {}
        if sdk_assets or any(q.get("type") == "box" for q in questions.values()):
            headers["TypeSafe-Danger-Zone-Images"] = "true"

        t0 = time.perf_counter()
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                raw_resp = sdk.system_one(
                    model=self.model,
                    state=state,
                    questions=dict(questions),
                    assets=sdk_assets if sdk_assets else None,
                    extra_headers=headers if headers else None,
                )
                break
            except Exception as exc:
                last_exc = exc
                status = getattr(exc, "status", None)
                if status in (408, 429, 500, 502, 503, 504, 529) and attempt < 3:
                    time.sleep(0.5 * (2**attempt))
                    continue
                msg = str(exc)
                if self._api_key:
                    msg = msg.replace(self._api_key, "[REDACTED]")
                raise RuntimeError(f"Jev live call failed ({type(exc).__name__}): {msg}") from None
        else:
            raise RuntimeError(f"Jev live call exhausted retries: {type(last_exc).__name__}")

        latency = time.perf_counter() - t0
        resp_dict = json.loads(raw_resp.model_dump_json())
        usage = resp_dict.get("usage") or {}
        today = datetime.datetime.now(datetime.UTC).date().isoformat()

        rec = {
            "key": key,
            "model": self.model,
            "recorded_on": today,
            "latency_seconds": round(latency, 4),
            "response": resp_dict,
        }
        with self._lock:
            self._cache[key] = rec
            self._append_cache(rec)
            self._stats.calls += 1
            self._stats.live_calls += 1
            self._stats.input_tokens += int(usage.get("input_tokens") or 0)
            self._stats.output_tokens += int(usage.get("output_tokens") or 0)
            self._stats.image_copies += copies
            self._stats.distinct_images += len(assets_map)
            self._stats.api_latency_seconds += latency
            self._stats.recorded_dates.add(today)
        return resp_dict
