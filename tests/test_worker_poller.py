from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest

from apps.worker.poller import ApiClient, Config, process_one, validate_api_url


def _pdf(tag: bytes, size: int = 1024) -> bytes:
    return b"%PDF-1.7\n" + tag * (size - 9)


def _report(rule_sha: str, policy_sha: str, **extra) -> bytes:
    ext = lambda s: {
        "source": s,
        "status": "unreviewed_candidates",
        "pages": 1,
        "covered_pages": 1,
        "unseen_by_page": [0],
        "available": 0,
        "selected": 0,
        "skipped": 0,
        "invalid": [],
        "empty": [],
        "rejected": [],
        "duplicates": 0,
        "disagreements": 0,
        "sites": [],
    }
    doc = {
        "review_required": True,
        "rule": ext(rule_sha),
        "policy": ext(policy_sha),
        "uncovered": [],
        "findings": [],
        "comparisons": [],
    }
    doc.update(extra)
    return json.dumps(doc).encode("utf-8")


class _MockServer:
    def __init__(self, rule_bytes: bytes, policy_bytes: bytes, *, tamper_rule: bool = False, lose_on_complete: bool = False, redirect_claim: bool = False):
        self.rule = rule_bytes
        self.policy = policy_bytes
        self.tamper_rule = tamper_rule
        self.lose_on_complete = lose_on_complete
        self.redirect_claim = redirect_claim
        self.job_id = "a" * 32
        self.lease = "b" * 64
        self.heartbeats: list[str] = []
        self.report_chunks: dict[int, bytes] = {}
        self.completed = None
        self.failed = None
        self.claimed = False
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send_json(self, status, payload):
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length)) if length else {}
                if self.path == "/v1/worker/claim":
                    if parent.redirect_claim:
                        self.send_response(302)
                        self.send_header("Location", "http://127.0.0.1:1/steal")
                        self.end_headers()
                        return
                    if parent.claimed:
                        return self._send_json(200, {"job": None})
                    parent.claimed = True
                    return self._send_json(
                        200,
                        {
                            "lease_token": parent.lease,
                            "job": {
                                "id": parent.job_id,
                                "state": "leased",
                                "attempts": 1,
                                "rule": {
                                    "size_bytes": len(parent.rule),
                                    "sha256": sha256(parent.rule).hexdigest(),
                                    "chunk_count": 1,
                                },
                                "policy": {
                                    "size_bytes": len(parent.policy),
                                    "sha256": sha256(parent.policy).hexdigest(),
                                    "chunk_count": 1,
                                },
                            },
                        },
                    )
                if self.path == f"/v1/worker/jobs/{parent.job_id}/heartbeat":
                    parent.heartbeats.append(body.get("stage", ""))
                    return self._send_json(200, {"job": {"id": parent.job_id}})
                if self.path == f"/v1/worker/jobs/{parent.job_id}/complete":
                    if parent.lose_on_complete:
                        return self._send_json(409, {"error": {"code": "stale_lease"}})
                    parent.completed = body
                    return self._send_json(200, {"job": {"id": parent.job_id, "state": "completed"}})
                if self.path == f"/v1/worker/jobs/{parent.job_id}/fail":
                    parent.failed = body
                    return self._send_json(200, {"job": {"id": parent.job_id, "state": "failed"}})
                self._send_json(404, {"error": {"code": "not_found"}})

            def do_GET(self):
                if self.path == f"/v1/worker/jobs/{parent.job_id}/files/rule/0":
                    data = b"NOTPDF" + parent.rule[6:] if parent.tamper_rule else parent.rule
                elif self.path == f"/v1/worker/jobs/{parent.job_id}/files/policy/0":
                    data = parent.policy
                else:
                    return self._send_json(404, {})
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("X-Chunk-Sha256", sha256(data).hexdigest())
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_PUT(self):
                length = int(self.headers.get("Content-Length", "0"))
                part = self.rfile.read(length)
                idx = int(self.path.rsplit("/", 1)[1])
                parent.report_chunks[idx] = part
                self._send_json(200, {"ok": True})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


class PollerTests(unittest.TestCase):
    def test_url_validation(self):
        validate_api_url("https://worker.example.workers.dev")
        validate_api_url("http://127.0.0.1:8787")
        with self.assertRaises(ValueError):
            validate_api_url("http://insecure.example.com")

    def test_happy_path_uploads_chunked_report(self):
        rule, policy = _pdf(b"R"), _pdf(b"P")
        with _MockServer(rule, policy) as srv, TemporaryDirectory() as tmp:
            cfg = Config(f"http://127.0.0.1:{srv.port}", "worker-token-0123456789", "test-laptop", Path(tmp), heartbeat_interval=5.0)
            client = ApiClient(cfg)

            def fake_runner(r_path: Path, p_path: Path, dest: Path):
                dest.mkdir(parents=True)
                raw = _report(sha256(r_path.read_bytes()).hexdigest(), sha256(p_path.read_bytes()).hexdigest(), pad="z" * 600_000)
                (dest / "review.json").write_bytes(raw)

            self.assertTrue(process_one(client, Path(tmp), fake_runner))
            self.assertIsNone(srv.failed)
            self.assertIsNotNone(srv.completed)
            self.assertEqual(srv.completed["chunk_count"], 2)
            self.assertIn("comparing", srv.heartbeats)
            # Verified source PDFs and review output are retained locally.
            attempt_dir = Path(tmp) / f"{srv.job_id}-a1"
            self.assertEqual((attempt_dir / "sources" / "rule.pdf").read_bytes(), rule)
            self.assertEqual((attempt_dir / "sources" / "policy.pdf").read_bytes(), policy)
            self.assertTrue((attempt_dir / "output" / "review.json").is_file())
            self.assertFalse(process_one(client, Path(tmp), fake_runner))

    def test_redirect_refused_without_forwarding_credentials(self):
        rule, policy = _pdf(b"R"), _pdf(b"P")
        with _MockServer(rule, policy, redirect_claim=True) as srv, TemporaryDirectory() as tmp:
            cfg = Config(f"http://127.0.0.1:{srv.port}", "worker-token-0123456789", "test-laptop", Path(tmp), heartbeat_interval=5.0)
            with self.assertRaises(Exception) as ctx:
                ApiClient(cfg).claim()
            self.assertIn("redirect", str(ctx.exception).lower())

    def test_bad_pdf_signature_fails_without_running_engine(self):
        rule, policy = _pdf(b"R"), _pdf(b"P")
        called = []
        with _MockServer(rule, policy, tamper_rule=True) as srv, TemporaryDirectory() as tmp:
            cfg = Config(f"http://127.0.0.1:{srv.port}", "worker-token-0123456789", "test-laptop", Path(tmp), heartbeat_interval=5.0)
            process_one(ApiClient(cfg), Path(tmp), lambda *_: called.append(True))
            self.assertEqual(called, [])
            self.assertEqual(srv.failed["error_code"], "invalid_pdf")
            self.assertFalse(srv.failed["retryable"])
            # Unverified tampered PDF must NOT be retained at final path.
            self.assertFalse((Path(tmp) / f"{srv.job_id}-a1" / "sources" / "rule.pdf").exists())

    def test_invalid_report_never_completes(self):
        rule, policy = _pdf(b"R"), _pdf(b"P")
        with _MockServer(rule, policy) as srv, TemporaryDirectory() as tmp:
            cfg = Config(f"http://127.0.0.1:{srv.port}", "worker-token-0123456789", "test-laptop", Path(tmp), heartbeat_interval=5.0)

            def bad_runner(_r, _p, dest: Path):
                dest.mkdir(parents=True)
                (dest / "review.json").write_bytes(_report(sha256(b"wrong").hexdigest(), sha256(policy).hexdigest()))

            process_one(ApiClient(cfg), Path(tmp), bad_runner)
            self.assertIsNone(srv.completed)
            self.assertEqual(srv.failed["error_code"], "report_invalid")

    def test_runner_error_is_sanitized_and_lease_loss_does_not_fail(self):
        rule, policy = _pdf(b"R"), _pdf(b"P")
        with _MockServer(rule, policy) as srv, TemporaryDirectory() as tmp:
            cfg = Config(f"http://127.0.0.1:{srv.port}", "worker-token-0123456789", "test-laptop", Path(tmp), heartbeat_interval=5.0)

            def boom(_r, _p, _d):
                raise RuntimeError("secret path /home/user/private.pdf")

            process_one(ApiClient(cfg), Path(tmp), boom)
            self.assertEqual(srv.failed["error_code"], "runner_error")
            self.assertTrue(srv.failed["retryable"])
            self.assertNotIn("private.pdf", srv.failed["error_message"])

        with _MockServer(rule, policy, lose_on_complete=True) as srv, TemporaryDirectory() as tmp:
            cfg = Config(f"http://127.0.0.1:{srv.port}", "worker-token-0123456789", "test-laptop", Path(tmp), heartbeat_interval=5.0)

            def ok_runner(r_path: Path, p_path: Path, dest: Path):
                dest.mkdir(parents=True)
                (dest / "review.json").write_bytes(_report(sha256(r_path.read_bytes()).hexdigest(), sha256(p_path.read_bytes()).hexdigest()))

            process_one(ApiClient(cfg), Path(tmp), ok_runner)
            self.assertIsNone(srv.completed)
            self.assertIsNone(srv.failed)


if __name__ == "__main__":
    unittest.main()
