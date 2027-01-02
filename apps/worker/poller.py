"""Outbound laptop poller wrapping the unchanged Phase 28 local runner.

Zero third-party dependencies (stdlib only). Connects outbound over HTTPS only
(http allowed strictly for 127.0.0.1/localhost tests). Never starts an inbound port,
never logs tokens or document text, and fails closed on missing config or bad inputs.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sys
from tempfile import TemporaryDirectory
import threading
import time
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_PDF_BYTES = 8_000_000
MAX_REPORT_BYTES = 2_000_000
MAX_PAGES = 200
CHUNK_BYTES = 524_288
SAFE_JOB_ID = re.compile(r"^[a-f0-9]{32}$")
HEX64 = re.compile(r"^[a-f0-9]{64}$")


class PollerError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class LeaseLostError(PollerError):
    def __init__(self, message: str = "Worker lease lost or expired."):
        super().__init__("lease_lost", message, retryable=False)


@dataclass(frozen=True)
class Config:
    api_url: str
    worker_token: str
    worker_id: str
    runs_dir: Path
    poll_interval: float = 10.0
    heartbeat_interval: float = 60.0
    request_timeout: float = 30.0

    @classmethod
    def from_env(cls) -> "Config":
        raw_url = os.environ.get("SUITSAI_API_URL", "").strip().rstrip("/")
        token = os.environ.get("SUITSAI_WORKER_TOKEN", "").strip()
        worker_id = os.environ.get("SUITSAI_WORKER_ID", "laptop-worker").strip()[:64]
        runs_dir = Path(
            os.environ.get(
                "SUITSAI_RUNS_DIR",
                str(Path(__file__).resolve().parents[2] / "data" / "runs"),
            )
        )
        poll_interval = float(os.environ.get("SUITSAI_POLL_INTERVAL", "10"))
        heartbeat_interval = float(os.environ.get("SUITSAI_HEARTBEAT_INTERVAL", "60"))
        if not raw_url:
            raise ValueError("SUITSAI_API_URL is required.")
        validate_api_url(raw_url)
        if len(token) < 16:
            raise ValueError("SUITSAI_WORKER_TOKEN is required (min 16 characters).")
        if not worker_id:
            raise ValueError("SUITSAI_WORKER_ID cannot be empty.")
        if poll_interval < 0.05 or heartbeat_interval < 0.1:
            raise ValueError("Invalid polling or heartbeat interval.")
        return cls(
            api_url=raw_url,
            worker_token=token,
            worker_id=worker_id,
            runs_dir=runs_dir,
            poll_interval=poll_interval,
            heartbeat_interval=heartbeat_interval,
        )


def validate_api_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme == "https" and parsed.netloc:
        return
    if parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"):
        return
    raise ValueError("SUITSAI_API_URL must use https:// (http allowed only for localhost).")


def _validate_pdf_bytes(raw: bytes, expected_size: int, expected_sha: str, label: str) -> None:
    if len(raw) != expected_size or not (1 <= len(raw) <= MAX_PDF_BYTES):
        raise PollerError("oversize_pdf", f"{label} PDF size mismatch.", retryable=False)
    if not raw.startswith(b"%PDF-"):
        raise PollerError("invalid_pdf", f"{label} file is missing %PDF- header.", retryable=False)
    actual_sha = sha256(raw).hexdigest()
    if actual_sha != expected_sha:
        raise PollerError("hash_mismatch", f"{label} PDF SHA-256 mismatch.", retryable=False)


def validate_report_bytes(raw: bytes, rule_sha: str, policy_sha: str) -> tuple[bytes, str]:
    if not (1 <= len(raw) <= MAX_REPORT_BYTES):
        raise PollerError("report_invalid", "Generated report size out of bounds.", retryable=False)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise PollerError("report_invalid", "Generated report is not valid UTF-8 JSON.", retryable=False)
    if not isinstance(obj, dict) or obj.get("review_required") is not True:
        raise PollerError("report_invalid", "Report missing review_required=true.", retryable=False)
    for side, expected in (("rule", rule_sha), ("policy", policy_sha)):
        ext = obj.get(side)
        if not isinstance(ext, dict) or ext.get("source") != expected:
            raise PollerError("report_invalid", f"Report {side} source hash mismatch.", retryable=False)
        pages = ext.get("pages")
        if type(pages) is not int or not (1 <= pages <= MAX_PAGES):
            raise PollerError("page_limit_exceeded", f"Report {side} page count invalid.", retryable=False)
    for key in ("uncovered", "findings", "comparisons"):
        if not isinstance(obj.get(key), list):
            raise PollerError("report_invalid", f"Report missing {key} list.", retryable=False)
    return raw, sha256(raw).hexdigest()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirect)


class ApiClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes, dict[str, str]]:
        hdrs = {"Authorization": f"Bearer {self.cfg.worker_token}", "User-Agent": "SuitsAI-Poller/1.0"}
        if headers:
            hdrs.update(headers)
        req = Request(self.cfg.api_url + path, data=body, headers=hdrs, method=method)
        try:
            with _OPENER.open(req, timeout=self.cfg.request_timeout) as resp:
                return resp.status, resp.read(), {k.lower(): v for k, v in resp.headers.items()}
        except HTTPError as exc:
            if 300 <= exc.code < 400:
                raise PollerError("runner_error", f"Refused HTTP redirect ({exc.code}) from job API.", retryable=False)
            data = exc.read() if exc.fp else b""
            return exc.code, data, {k.lower(): v for k, v in (exc.headers or {}).items()}
        except (URLError, TimeoutError, OSError) as exc:
            raise PollerError("runner_error", f"Network error talking to job API ({type(exc).__name__}).", retryable=True)

    def _json(self, method: str, path: str, payload: dict) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8")
        status, raw, _ = self._request(
            method, path, body=data, headers={"Content-Type": "application/json"}
        )
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            parsed = {}
        return status, parsed

    def claim(self) -> tuple[dict | None, str | None]:
        status, data = self._json("POST", "/v1/worker/claim", {"worker_id": self.cfg.worker_id})
        if status != 200:
            raise PollerError("runner_error", f"Claim failed with HTTP {status}.", retryable=True)
        return data.get("job"), data.get("lease_token")

    def heartbeat(self, job_id: str, lease_token: str, attempt: int, stage: str) -> None:
        status, _ = self._json(
            "POST",
            f"/v1/worker/jobs/{job_id}/heartbeat",
            {"lease_token": lease_token, "attempt": attempt, "stage": stage},
        )
        if status == 409:
            raise LeaseLostError()
        if status != 200:
            raise PollerError("runner_error", f"Heartbeat failed with HTTP {status}.", retryable=True)

    def download_pdf(self, job: dict, side: str, lease_token: str) -> bytes:
        desc = job[side]
        expected_size = desc["size_bytes"]
        expected_sha = desc["sha256"]
        chunk_count = desc["chunk_count"]
        attempt = job["attempts"]
        buf = bytearray()
        for idx in range(chunk_count):
            status, raw, hdrs = self._request(
                "GET",
                f"/v1/worker/jobs/{job['id']}/files/{side}/{idx}",
                headers={"X-Lease-Token": lease_token, "X-Job-Attempt": str(attempt)},
            )
            if status == 409:
                raise LeaseLostError()
            if status != 200:
                raise PollerError("runner_error", f"Download {side} chunk {idx} failed (HTTP {status}).", retryable=True)
            declared = hdrs.get("x-chunk-sha256")
            if declared and sha256(raw).hexdigest() != declared:
                raise PollerError("hash_mismatch", f"{side} chunk {idx} SHA-256 mismatch.", retryable=True)
            buf.extend(raw)
        data = bytes(buf)
        _validate_pdf_bytes(data, expected_size, expected_sha, side)
        return data

    def upload_report(self, job: dict, lease_token: str, report_bytes: bytes, report_sha: str) -> int:
        attempt = job["attempts"]
        chunk_count = (len(report_bytes) + CHUNK_BYTES - 1) // CHUNK_BYTES
        for idx in range(chunk_count):
            part = report_bytes[idx * CHUNK_BYTES : (idx + 1) * CHUNK_BYTES]
            part_sha = sha256(part).hexdigest()
            status, _, _ = self._request(
                "PUT",
                f"/v1/worker/jobs/{job['id']}/report/{idx}",
                body=part,
                headers={
                    "Content-Type": "application/octet-stream",
                    "X-Lease-Token": lease_token,
                    "X-Job-Attempt": str(attempt),
                    "X-Chunk-Sha256": part_sha,
                },
            )
            if status == 409:
                raise LeaseLostError()
            if status != 200:
                raise PollerError("runner_error", f"Report chunk {idx} upload failed (HTTP {status}).", retryable=True)
        return chunk_count

    def complete(
        self, job: dict, lease_token: str, report_size: int, report_sha: str, chunk_count: int
    ) -> dict:
        status, data = self._json(
            "POST",
            f"/v1/worker/jobs/{job['id']}/complete",
            {
                "lease_token": lease_token,
                "attempt": job["attempts"],
                "report_size": report_size,
                "report_sha256": report_sha,
                "chunk_count": chunk_count,
            },
        )
        if status == 409:
            raise LeaseLostError()
        if status != 200:
            code = (data.get("error") or {}).get("code", "report_invalid")
            raise PollerError(code if code == "report_invalid" else "runner_error", f"Complete failed (HTTP {status}).", retryable=False)
        return data.get("job", {})

    def fail(self, job: dict, lease_token: str, code: str, message: str, retryable: bool) -> None:
        self._json(
            "POST",
            f"/v1/worker/jobs/{job['id']}/fail",
            {
                "lease_token": lease_token,
                "attempt": job["attempts"],
                "error_code": code,
                "error_message": message[:240],
                "retryable": retryable,
            },
        )


def _default_runner(rule_path: Path, policy_path: Path, destination: Path) -> None:
    from benchmark.phase28.__main__ import run

    run(rule_path, policy_path, destination)


def _classify_runner_error(exc: Exception) -> PollerError:
    msg = str(exc).lower()
    if "encrypted" in msg:
        return PollerError("encrypted_pdf", "PDF is encrypted or unreadable.", retryable=False)
    if "oversized" in msg or "too large" in msg:
        return PollerError("oversize_pdf", "PDF exceeds processing limits.", retryable=False)
    if "expected a digital pdf" in msg or "missing source" in msg or "unreadable" in msg:
        return PollerError("invalid_pdf", "Expected readable digital PDFs.", retryable=False)
    return PollerError("runner_error", "Local review runner failed.", retryable=True)


def process_one(
    client: ApiClient,
    runs_dir: Path,
    runner: Callable[[Path, Path, Path], None] = _default_runner,
) -> bool:
    """Claim and process at most one queued job. Returns True if a job was claimed."""
    job, lease_token = client.claim()
    if not job:
        return False
    job_id = job.get("id", "")
    if not SAFE_JOB_ID.match(job_id) or not lease_token or not HEX64.match(lease_token):
        raise PollerError("runner_error", "API returned malformed job lease.", retryable=False)

    stop_hb = threading.Event()
    lease_lost = threading.Event()
    stage_lock = threading.Lock()
    current_stage = ["ingesting"]

    def set_stage(name: str) -> None:
        with stage_lock:
            current_stage[0] = name

    def heartbeat_loop() -> None:
        while not stop_hb.wait(client.cfg.heartbeat_interval):
            with stage_lock:
                st = current_stage[0]
            try:
                client.heartbeat(job_id, lease_token, job["attempts"], st)
            except LeaseLostError:
                lease_lost.set()
                return
            except PollerError:
                # Transient heartbeat blip; next tick retries before lease expires.
                continue

    hb = threading.Thread(target=heartbeat_loop, daemon=True)
    hb.start()
    try:
        client.heartbeat(job_id, lease_token, job["attempts"], "ingesting")
        # Retain verified source PDFs alongside review output under ignored local data/runs/.
        attempt_dir = runs_dir / f"{job_id}-a{job['attempts']}"
        sources_dir = attempt_dir / "sources"
        sources_dir.mkdir(parents=True, exist_ok=True)
        rule_path = sources_dir / "rule.pdf"
        policy_path = sources_dir / "policy.pdf"
        for side, target in (("rule", rule_path), ("policy", policy_path)):
            with TemporaryDirectory(dir=sources_dir, prefix=f".{side}-") as staging:
                staged = Path(staging) / f"{side}.pdf"
                staged.write_bytes(client.download_pdf(job, side, lease_token))
                os.replace(staged, target)
        if lease_lost.is_set():
            raise LeaseLostError()

        set_stage("comparing")
        client.heartbeat(job_id, lease_token, job["attempts"], "comparing")
        dest = attempt_dir / "output"
        try:
            runner(rule_path, policy_path, dest)
        except PollerError:
            raise
        except Exception as exc:
            raise _classify_runner_error(exc)

        if lease_lost.is_set():
            raise LeaseLostError()

        set_stage("uploading_report")
        client.heartbeat(job_id, lease_token, job["attempts"], "uploading_report")
        review_file = dest / "review.json"
        if not review_file.is_file():
            raise PollerError("report_invalid", "Runner did not produce review.json.", retryable=False)
        report_bytes, report_sha = validate_report_bytes(
            review_file.read_bytes(),
            job["rule"]["sha256"],
            job["policy"]["sha256"],
        )
        chunk_count = client.upload_report(job, lease_token, report_bytes, report_sha)
        if lease_lost.is_set():
            raise LeaseLostError()
        client.complete(job, lease_token, len(report_bytes), report_sha, chunk_count)
    except LeaseLostError:
        # Lease already expired or replaced by a newer attempt; do not call fail.
        return True
    except PollerError as exc:
        try:
            client.fail(job, lease_token, exc.code, exc.message, exc.retryable)
        except PollerError:
            pass
    finally:
        stop_hb.set()
        hb.join(timeout=2.0)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Outbound SuitsAI Phase 29B laptop poller")
    parser.add_argument("--once", action="store_true", help="Claim/process at most one job then exit")
    args = parser.parse_args(argv)

    cfg = Config.from_env()
    client = ApiClient(cfg)
    stopping = threading.Event()

    def _stop(_sig, _frame) -> None:
        stopping.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    if args.once:
        process_one(client, cfg.runs_dir)
        return 0

    while not stopping.is_set():
        try:
            worked = process_one(client, cfg.runs_dir)
        except PollerError as exc:
            print(f"poller error: {exc.code}: {exc.message}", file=sys.stderr, flush=True)
            worked = False
        if not worked:
            stopping.wait(cfg.poll_interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
