"""S3-compatible private object storage interface and implementation."""

from dataclasses import dataclass
from typing import Protocol

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings


@dataclass(frozen=True)
class StoredObjectMeta:
    """Metadata returned from S3 HEAD."""

    content_length: int
    content_type: str | None
    etag: str | None


class StorageProvider(Protocol):
    """Protocol for private object storage (MinIO locally, R2/S3 in prod)."""

    def generate_presigned_put(
        self,
        *,
        key: str,
        content_type: str,
        expires_in: int = 300,
    ) -> str: ...

    def generate_presigned_get(
        self,
        *,
        key: str,
        filename: str,
        expires_in: int = 300,
        disposition: str = "inline",
    ) -> str: ...

    def head_object(self, key: str) -> StoredObjectMeta | None: ...

    def get_header_bytes(self, key: str, num_bytes: int = 16) -> bytes: ...

    def get_bytes(self, key: str) -> bytes: ...

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None: ...

    def delete_object(self, key: str) -> None: ...


class S3StorageProvider:
    """Boto3 S3-compatible storage provider."""

    def __init__(self) -> None:
        settings = get_settings()
        self._bucket = settings.s3_bucket_name
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
        self._internal = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region,
            use_ssl=settings.s3_use_ssl,
            config=cfg,
        )
        self._public = boto3.client(
            "s3",
            endpoint_url=settings.s3_public_endpoint_url or settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region,
            use_ssl=settings.s3_use_ssl,
            config=cfg,
        )

    def generate_presigned_put(
        self,
        *,
        key: str,
        content_type: str,
        expires_in: int = 300,
    ) -> str:
        return str(
            self._public.generate_presigned_url(
                ClientMethod="put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in,
            )
        )

    def generate_presigned_get(
        self,
        *,
        key: str,
        filename: str,
        expires_in: int = 300,
        disposition: str = "inline",
    ) -> str:
        safe_name = filename.replace('"', "")
        return str(
            self._public.generate_presigned_url(
                ClientMethod="get_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ResponseContentDisposition": f'{disposition}; filename="{safe_name}"',
                },
                ExpiresIn=expires_in,
            )
        )

    def head_object(self, key: str) -> StoredObjectMeta | None:
        try:
            resp = self._internal.head_object(Bucket=self._bucket, Key=key)
            return StoredObjectMeta(
                content_length=int(resp["ContentLength"]),
                content_type=resp.get("ContentType"),
                etag=resp.get("ETag"),
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise

    def get_header_bytes(self, key: str, num_bytes: int = 16) -> bytes:
        resp = self._internal.get_object(
            Bucket=self._bucket,
            Key=key,
            Range=f"bytes=0-{max(num_bytes - 1, 0)}",
        )
        body = resp["Body"]
        try:
            return bytes(body.read(num_bytes))
        finally:
            body.close()

    def get_bytes(self, key: str) -> bytes:
        resp = self._internal.get_object(Bucket=self._bucket, Key=key)
        body = resp["Body"]
        try:
            return bytes(body.read())
        finally:
            body.close()

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> None:
        self._internal.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def delete_object(self, key: str) -> None:
        self._internal.delete_object(Bucket=self._bucket, Key=key)


def get_storage_provider() -> StorageProvider:
    """Dependency provider for S3-compatible object storage."""
    return S3StorageProvider()
