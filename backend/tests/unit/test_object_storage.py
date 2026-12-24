import hashlib
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest
from pydantic import SecretStr

from rankrise.platform.object_storage import Bucket, UploadError, authorization, put_object

NOW = datetime(2013, 5, 24, tzinfo=UTC)


def test_signature_matches_the_example_in_the_aws_documentation() -> None:
    """The "PUT Object" example of the S3 Signature Version 4 docs, with its sample keys."""
    bucket = Bucket(
        endpoint="https://examplebucket.s3.amazonaws.com",
        name="examplebucket",
        access_key_id="AKIAIOSFODNN7EXAMPLE",
        secret_access_key=SecretStr("wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"),
        region="us-east-1",
    )
    headers = {
        "date": "Fri, 24 May 2013 00:00:00 GMT",
        "host": "examplebucket.s3.amazonaws.com",
        "x-amz-content-sha256": hashlib.sha256(b"Welcome to Amazon S3.").hexdigest(),
        "x-amz-date": "20130524T000000Z",
        "x-amz-storage-class": "REDUCED_REDUNDANCY",
    }
    assert authorization(bucket, "PUT", "/test%24file.text", headers, NOW).endswith(
        "Signature=98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd"
    )


class FakeStorage(BaseHTTPRequestHandler):
    status: ClassVar[int] = 200
    received: ClassVar[list[tuple[str, bytes]]] = []

    def do_PUT(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.received.append((self.path, body))
        self.send_response(self.status)
        self.end_headers()
        if self.status != 200:
            self.wfile.write(b"<Error><Code>NoSuchBucket</Code></Error>")

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> Iterator[Bucket]:
    monkeypatch.setattr(FakeStorage, "received", [])
    server = HTTPServer(("127.0.0.1", 0), FakeStorage)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Bucket(f"http://127.0.0.1:{server.server_port}", "backups", "id", SecretStr("secret"))
    server.shutdown()
    server.server_close()


def test_put_object_sends_the_body_to_the_key(storage: Bucket) -> None:
    put_object(storage, "prod/a.dump", b"data", NOW)
    assert FakeStorage.received == [("/backups/prod/a.dump", b"data")]


def test_a_refused_upload_names_the_cause(storage: Bucket, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeStorage, "status", 404)
    with pytest.raises(UploadError, match="HTTP 404: NoSuchBucket"):
        put_object(storage, "prod/a.dump", b"data", NOW)
