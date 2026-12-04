"""Cloudflare R2（S3 相容）存取與檔案類型檢查。"""

from functools import lru_cache
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from .config import get_settings

UPLOAD_URL_TTL = 600  # 10 分鐘
DOWNLOAD_URL_TTL = 300  # 5 分鐘
SNIFF_BYTES = 16


def _is_webp(head: bytes) -> bool:
    return head[:4] == b"RIFF" and head[8:12] == b"WEBP"


# 類型白名單：content type → 檔頭檢查
ALLOWED_TYPES = {
    "image/jpeg": lambda h: h.startswith(b"\xff\xd8\xff"),
    "image/png": lambda h: h.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/gif": lambda h: h.startswith((b"GIF87a", b"GIF89a")),
    "image/webp": _is_webp,
    "application/pdf": lambda h: h.startswith(b"%PDF-"),
}


def matches_type(content_type: str, head: bytes) -> bool:
    check = ALLOWED_TYPES.get(content_type)
    return check is not None and check(head)


@lru_cache
def s3():
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=f"https://{s.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=s.r2_access_key_id,
        aws_secret_access_key=s.r2_secret_access_key,
        region_name="auto",
        config=Config(
            signature_version="s3v4",
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def _bucket() -> str:
    return get_settings().r2_bucket


def presign_upload(key: str, content_type: str, size: int) -> str:
    # Content-Type 與 Content-Length 都納入簽章，瀏覽器送的值必須一致
    return s3().generate_presigned_url(
        "put_object",
        Params={"Bucket": _bucket(), "Key": key, "ContentType": content_type, "ContentLength": size},
        ExpiresIn=UPLOAD_URL_TTL,
    )


def presign_download(key: str, filename: str) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "").strip() or "download"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
    return s3().generate_presigned_url(
        "get_object",
        Params={"Bucket": _bucket(), "Key": key, "ResponseContentDisposition": disposition},
        ExpiresIn=DOWNLOAD_URL_TTL,
    )


def head_object(key: str) -> dict | None:
    try:
        return s3().head_object(Bucket=_bucket(), Key=key)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def read_head(key: str, n: int = SNIFF_BYTES) -> bytes:
    obj = s3().get_object(Bucket=_bucket(), Key=key, Range=f"bytes=0-{n - 1}")
    return obj["Body"].read()


def delete_object(key: str) -> None:
    s3().delete_object(Bucket=_bucket(), Key=key)
