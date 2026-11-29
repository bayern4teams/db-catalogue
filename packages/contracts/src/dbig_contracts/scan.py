"""Signed, versioned scan requests shared by requester and site collectors."""

from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .artifact import canonical
from .errors import OperatorError


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ir_version: str = Field(default="1.0", description="Request format version, major 1 only.")
    id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="The scan request id: names the scan everywhere (collector status, assembly).",
    )
    source_id: str = Field(
        min_length=1,
        description="The database to scan, one of the operator's `sources.toml` ids.",
    )
    scopes: list[str] = Field(
        min_length=1,
        description="Namespaces (schemas, databases) the collector may read; each must be in "
        "the operator's list for this source.",
    )
    capabilities: list[Literal["metadata", "sample", "history"]] = Field(
        min_length=1,
        description="What to collect: structure only (`metadata`), plus value samples, plus "
        "server history. `metadata` is all v1 deployments serve.",
    )
    reason: str = Field(
        min_length=1, max_length=256, description="Why the scan runs; stored for the operator."
    )
    requester_id: str = Field(min_length=1, description="Who asked, for the operator's log.")
    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="A resubmit with the same key and same content is not run twice.",
    )
    issued_at: datetime = Field(description="UTC time the request was made.")
    expires_at: datetime = Field(
        description="UTC deadline; a scan not started by it fails as expired."
    )
    reply_location: str = Field(
        min_length=1,
        description="Where the receipt goes; `local-receipt` is the only v1 value.",
    )

    @field_validator("ir_version")
    @classmethod
    def version(cls, value: str) -> str:
        if not value.startswith("1.") or not value[2:].isdecimal():
            raise ValueError("unsupported request major version")
        return value

    @model_validator(mode="after")
    def valid_window(self) -> ScanRequest:
        if (
            self.issued_at.tzinfo is None
            or self.expires_at.tzinfo is None
            or self.expires_at <= self.issued_at
        ):
            raise ValueError("invalid scan request time window")
        return self


class SignedScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: ScanRequest = Field(description="The scan request itself, unchanged.")
    key_id: str = Field(description="Which signing key signed it; the collector knows its keys.")
    signature: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="HMAC-SHA-256 hex of the canonical request, verifying the sender.",
    )


class ScanReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ir_version: str = Field(default="1.0", description="Receipt format version, major 1 only.")
    request_id: str = Field(description="The `id` of the scan request this receipt answers.")
    status: Literal["submitted", "queued", "running", "complete", "failed"] = Field(
        description="How far the scan got; poll until `complete` or `failed`."
    )
    received_at: datetime = Field(description="UTC time the collector accepted the request.")
    bundle_path: str | None = Field(
        default=None,
        description="Where the sealed bundle was written, once complete (shared volume path).",
    )
    # Why a scan failed: the collector's one-line operator message, or only the exception type
    # for anything else, whose text could carry connection details. Absent unless failed.
    error: str | None = Field(
        default=None,
        max_length=1024,
        description="Why the scan failed (an operator message, never raw connection details); "
        "absent unless status is `failed`.",
    )


def sign_scan(request: ScanRequest, key_id: str, key: bytes) -> SignedScanRequest:
    if len(key) < 32:
        raise OperatorError("scan signing key must hold at least 32 bytes; generate a longer one")
    payload = canonical({"key_id": key_id, "request": request.model_dump(mode="json")})
    signature = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return SignedScanRequest(request=request, key_id=key_id, signature=signature)


def verify_scan(envelope: SignedScanRequest, key: bytes, *, clock_skew_seconds: int = 0) -> None:
    expected = sign_scan(envelope.request, envelope.key_id, key).signature
    if not hmac.compare_digest(expected, envelope.signature):
        raise OperatorError("invalid scan signature")
    now = datetime.now(UTC)
    if envelope.request.expires_at <= now or envelope.request.issued_at > now + timedelta(
        seconds=clock_skew_seconds
    ):
        raise OperatorError("expired or future scan request")
