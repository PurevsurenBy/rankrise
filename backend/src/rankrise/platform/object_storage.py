"""Uploads to S3-compatible storage (Cloudflare R2), signed with AWS Signature Version 4."""

import hashlib
import hmac
import re
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit

from pydantic import SecretStr

UPLOAD_TIMEOUT_SECONDS = 300


class UploadError(Exception):
    """The storage service refused the upload."""


@dataclass(frozen=True)
class Bucket:
    endpoint: str
    name: str
    access_key_id: str
    secret_access_key: SecretStr
    region: str = "auto"  # R2 has a single region


def authorization(
    bucket: Bucket, method: str, path: str, headers: Mapping[str, str], now: datetime
) -> str:
    """The Authorization header for a request without a query string.

    `path` is already percent-encoded. `headers` has lowercase names and must include
    host, x-amz-date and x-amz-content-sha256; all of them are signed.
    """
    signed_headers = ";".join(sorted(headers))
    canonical_headers = "".join(f"{name}:{headers[name].strip()}\n" for name in sorted(headers))
    canonical_request = "\n".join(
        [method, path, "", canonical_headers, signed_headers, headers["x-amz-content-sha256"]]
    )
    date = f"{now:%Y%m%d}"
    scope = f"{date}/{bucket.region}/s3/aws4_request"
    to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            headers["x-amz-date"],
            scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ]
    )
    key = f"AWS4{bucket.secret_access_key.get_secret_value()}".encode()
    for part in (date, bucket.region, "s3", "aws4_request"):
        key = hmac.digest(key, part.encode(), "sha256")
    signature = hmac.digest(key, to_sign.encode(), "sha256").hex()
    return (
        f"AWS4-HMAC-SHA256 Credential={bucket.access_key_id}/{scope},"
        f"SignedHeaders={signed_headers},Signature={signature}"
    )


def put_object(bucket: Bucket, key: str, body: bytes, now: datetime) -> None:
    """Store `body` under `key`. `now` must be real time: the service rejects clock skew."""
    now = now.astimezone(UTC)
    path = quote(f"/{bucket.name}/{key}")
    headers = {
        "host": urlsplit(bucket.endpoint).netloc,
        "content-type": "application/octet-stream",
        "x-amz-content-sha256": hashlib.sha256(body).hexdigest(),
        "x-amz-date": f"{now:%Y%m%dT%H%M%SZ}",
    }
    headers["authorization"] = authorization(bucket, "PUT", path, headers, now)
    request = urllib.request.Request(  # noqa: S310  # URL comes from our own config
        bucket.endpoint + path, data=body, headers=headers, method="PUT"
    )
    try:
        with urllib.request.urlopen(request, timeout=UPLOAD_TIMEOUT_SECONDS):  # noqa: S310
            pass
    except urllib.error.HTTPError as exc:
        # S3 errors name the cause in <Code>, e.g. SignatureDoesNotMatch or NoSuchBucket.
        code = re.search(rb"<Code>(\w+)</Code>", exc.read())
        reason = code[1].decode() if code else exc.reason
        raise UploadError(f"upload failed with HTTP {exc.code}: {reason}") from exc
