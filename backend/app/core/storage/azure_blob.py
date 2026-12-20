"""Azure Blob Storage backend registered as ``azure``.

Differences from the S3-compatible path that this adapter owns rather than
papers over:

* Pre-authorised URLs use **shared access signatures** (SAS), not S3 presign.
* Unknown-length uploads **stage blocks** then ``commit_block_list`` (Azure has
  no ``length=-1`` multipart equivalent).
* Customer encryption is **customer-provided key (CPK)** per request when
  enabled, not SSE-KMS with an ARN. Account-level CMK via Key Vault is outside
  this per-object API; see :meth:`AzureBlobBackend._customer_provided_key`.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import BinaryIO, Iterator
from app.core.config import settings
from app.core.storage.base import (
    StorageAuthorizationError,
    StorageConfigurationError,
    StorageObjectNotFoundError,
    StorageUnavailableError,
)

log = logging.getLogger(__name__)

# Well-known Azurite / emulator account (Microsoft documented).
AZURITE_ACCOUNT_NAME = "devstoreaccount1"
AZURITE_ACCOUNT_KEY = (
    "Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/"
    "K1SZFPTOtr/KBHBeksoGMGw=="
)

_AUTH_STATUS = frozenset({401, 403})
_NOT_FOUND_STATUS = frozenset({404})


def _translate_azure_error(exc: BaseException, *, object_key: str | None = None) -> Exception:
    """Map Azure SDK exceptions onto the shared storage taxonomy.

    Callers must never observe ``azure.core.exceptions`` types.
    """
    try:
        from azure.core.exceptions import (
            ClientAuthenticationError,
            HttpResponseError,
            ResourceNotFoundError,
            ServiceRequestError,
            ServiceResponseError,
        )
    except ImportError as import_exc:  # pragma: no cover - dependency required at runtime
        return StorageConfigurationError(
            f"azure-storage-blob is required for the azure backend: {import_exc}"
        )

    if isinstance(exc, ResourceNotFoundError):
        return StorageObjectNotFoundError(object_key or str(exc))
    if isinstance(exc, ClientAuthenticationError):
        return StorageAuthorizationError(f"Azure Blob authorization failed: {exc}")

    if isinstance(exc, HttpResponseError):
        status = getattr(exc, "status_code", None)
        code = (getattr(exc, "error_code", None) or "") or ""
        code_l = str(code).lower()
        if status in _NOT_FOUND_STATUS or code_l in {
            "blobnotfound",
            "containernotfound",
            "resourcenotfound",
        }:
            return StorageObjectNotFoundError(object_key or code or str(exc))
        if status in _AUTH_STATUS or code_l in {
            "authenticationfailed",
            "authorizationfailure",
            "authorizationpermissionmismatch",
            "invalidauthenticationinfo",
        }:
            return StorageAuthorizationError(
                f"Azure Blob authorization failed ({code or status}): {exc}"
            )
        return StorageUnavailableError(
            f"Azure Blob request failed ({code or status or 'unknown'}): {exc}"
        )

    if isinstance(exc, (ServiceRequestError, ServiceResponseError)):
        return StorageUnavailableError(f"Azure Blob service unavailable: {exc}")

    # Catch-all for other azure.core.exceptions.AzureError subclasses.
    azure_error_type: type | tuple = ()
    try:
        from azure.core.exceptions import AzureError

        azure_error_type = AzureError
    except ImportError:
        pass
    if azure_error_type and isinstance(exc, azure_error_type):
        return StorageUnavailableError(f"Azure Blob request failed: {exc}")

    return StorageUnavailableError(f"Azure Blob unexpected failure: {exc}")


class AzureBlobBackend:
    """Blob Storage adapter satisfying :class:`~app.core.storage.base.StorageBackend`."""

    def __init__(
        self,
        *,
        container: str | None = None,
        region: str | None = None,
        account_name: str | None = None,
        credential_reference: str | None = None,
        service_client: object | None = None,
        account_key: str | None = None,
        blob_endpoint: str | None = None,
    ) -> None:
        self._container = (
            container if container is not None else (settings.azure_blob_container or "")
        )
        self._region = region
        self._account_name = (
            account_name
            if account_name is not None
            else (settings.azure_blob_account_name or "")
        )
        self._credential_reference = (
            credential_reference
            if credential_reference is not None
            else settings.azure_blob_credential_reference
        )
        self._service_client_override = service_client
        self._account_key_override = account_key
        self._blob_endpoint_override = blob_endpoint
        self._resolved_account_key: str | None = account_key

    @property
    def container(self) -> str:
        return self._container

    @property
    def region(self) -> str | None:
        return self._region

    def _require_configured(self) -> None:
        if not (self._account_name or "").strip():
            raise StorageConfigurationError(
                "azure_blob_account_name is required when using the azure storage backend"
            )
        if not (self._container or "").strip():
            raise StorageConfigurationError(
                "azure_blob_container is required when using the azure storage backend"
            )

    def _resolve_secret_material(self) -> str:
        """Resolve ``azure_blob_credential_reference`` to a connection string or account key.

        The setting holds an **environment variable name** (or documents a Key Vault
        URI). This backend never treats the setting value itself as the secret, and
        does not fetch Key Vault secrets — operators must materialise the secret into
        an env var first.
        """
        if self._account_key_override:
            return self._account_key_override
        ref = (self._credential_reference or "").strip()
        if not ref:
            raise StorageConfigurationError(
                "azure_blob_credential_reference is required (environment variable "
                "name whose value is the account key or connection string)"
            )
        if ref.lower().startswith("https://") or "vault.azure.net" in ref.lower():
            raise StorageConfigurationError(
                "azure_blob_credential_reference must be an environment variable name, "
                "not a Key Vault URI. Materialise the secret into an env var and name "
                f"that variable here (got {ref!r})."
            )
        secret = os.environ.get(ref)
        if secret is None or not str(secret).strip():
            raise StorageConfigurationError(
                f"environment variable {ref!r} named by azure_blob_credential_reference "
                "is unset or empty"
            )
        return str(secret).strip()

    def _service_client(self):
        if self._service_client_override is not None:
            return self._service_client_override
        self._require_configured()
        try:
            from azure.storage.blob import BlobServiceClient
        except ImportError as exc:
            raise StorageConfigurationError(
                f"azure-storage-blob is required for the azure backend: {exc}"
            ) from exc

        material = self._resolve_secret_material()
        try:
            if "AccountKey=" in material or "SharedAccessSignature=" in material:
                client = BlobServiceClient.from_connection_string(material)
                # Prefer explicit account name from settings when present.
                if self._account_name and getattr(client, "account_name", None):
                    pass
                # Extract account key for SAS generation when connection string used.
                for part in material.split(";"):
                    if part.startswith("AccountKey="):
                        self._resolved_account_key = part.split("=", 1)[1]
                        break
                return client

            endpoint = self._blob_endpoint_override
            if not endpoint:
                # Azurite / custom emulator endpoints use path-style account URLs.
                if self._account_name == AZURITE_ACCOUNT_NAME and not settings.minio_secure:
                    # Host-side tests set AZURE_BLOB_ENDPOINT; default public Azure.
                    endpoint = os.environ.get(
                        "AZURE_BLOB_ENDPOINT",
                        f"https://{self._account_name}.blob.core.windows.net",
                    )
                else:
                    endpoint = os.environ.get(
                        "AZURE_BLOB_ENDPOINT",
                        f"https://{self._account_name}.blob.core.windows.net",
                    )
            self._resolved_account_key = material
            return BlobServiceClient(account_url=endpoint, credential=material)
        except StorageConfigurationError:
            raise
        except Exception as exc:
            raise StorageConfigurationError(
                f"failed to construct Azure Blob client for account "
                f"{self._account_name!r}: {exc}"
            ) from exc

    def _blob_client(self, object_key: str):
        return self._service_client().get_blob_client(
            container=self._container, blob=object_key
        )

    def _account_key_for_sas(self) -> str:
        if self._resolved_account_key:
            return self._resolved_account_key
        material = self._resolve_secret_material()
        if "AccountKey=" in material:
            for part in material.split(";"):
                if part.startswith("AccountKey="):
                    key = part.split("=", 1)[1]
                    self._resolved_account_key = key
                    return key
            raise StorageConfigurationError(
                "connection string in credential env var has no AccountKey= field"
            )
        self._resolved_account_key = material
        return material

    def ensure_container(self) -> None:
        """Create the container if missing (best-effort, matches S3 ensure_bucket)."""
        try:
            client = self._service_client()
            try:
                client.create_container(self._container)
                log.info("Created Azure Blob container %s", self._container)
            except Exception as exc:
                mapped = _translate_azure_error(exc)
                # Already exists is fine; ResourceExistsError maps to unavailable —
                # treat conflict / exists as soft success.
                from azure.core.exceptions import ResourceExistsError

                if isinstance(exc, ResourceExistsError):
                    return
                status = getattr(exc, "status_code", None)
                code = str(getattr(exc, "error_code", "") or "").lower()
                if status == 409 or code in {"containeralreadyexists", "containerexists"}:
                    return
                if isinstance(mapped, StorageAuthorizationError):
                    raise mapped from exc
                if isinstance(mapped, StorageConfigurationError):
                    raise mapped from exc
                log.warning("Azure ensure_container: %s", exc)
        except StorageConfigurationError:
            raise
        except StorageAuthorizationError:
            raise

    def _customer_provided_key(self, kms_key_reference: str | None):
        """Build Azure CPK from ``kms_key_reference`` when CMK-style uploads are enabled.

        Bring-your-own-key survival
        ===========================

        Organisation ``kms_key_reference`` was designed for S3 SSE-KMS (ARN or alias).
        Azure's equivalents diverge:

        * **Account-level CMK** (Key Vault) is configured on the storage account, not
          passed per ``put_object``. A Key Vault URI in ``kms_key_reference`` **cannot**
          drive per-object encryption through this API.
        * **Per-request CPK** needs the raw AES-256 key material (base64), not an ARN.

        Therefore existing S3 ARN / ``alias/…`` values **do not** survive unchanged.
        When ``azure_blob_customer_managed_keys_enabled`` is true and the org field
        holds base64-encoded 32-byte key material, we apply
        :class:`azure.storage.blob.CustomerProvidedEncryptionKey`. Otherwise we raise
        :class:`StorageConfigurationError` naming the mismatch, or ignore the reference
        when the feature flag is off (same soft behaviour as S3 with KMS disabled).
        """
        ref = (kms_key_reference or "").strip()
        if not ref or not settings.azure_blob_customer_managed_keys_enabled:
            return None
        lower = ref.lower()
        if lower.startswith("arn:") or lower.startswith("alias/") or "vault.azure.net" in lower:
            raise StorageConfigurationError(
                "organizations.kms_key_reference cannot drive Azure encryption as an "
                "S3 KMS ARN/alias or Key Vault URI. Configure account-level CMK on the "
                "storage account, or store base64-encoded AES-256 customer-provided key "
                "(CPK) material in kms_key_reference when "
                "AZURE_BLOB_CUSTOMER_MANAGED_KEYS_ENABLED=true."
            )
        if lower.startswith("https://"):
            raise StorageConfigurationError(
                "Key Vault HTTPS URIs are not usable as Azure CPK material; see "
                "azure_blob_customer_managed_keys_enabled documentation."
            )
        try:
            from azure.storage.blob import CustomerProvidedEncryptionKey
        except ImportError as exc:
            raise StorageConfigurationError(
                f"azure-storage-blob is required for CPK: {exc}"
            ) from exc
        try:
            key_bytes = base64.b64decode(ref, validate=True)
        except Exception as exc:
            raise StorageConfigurationError(
                "Azure CPK kms_key_reference must be standard base64 encoding a "
                f"32-byte AES key: {exc}"
            ) from exc
        if len(key_bytes) != 32:
            raise StorageConfigurationError(
                f"Azure CPK must decode to exactly 32 bytes, got {len(key_bytes)}"
            )
        key_b64 = base64.b64encode(key_bytes).decode("ascii")
        key_hash = base64.b64encode(hashlib.sha256(key_bytes).digest()).decode("ascii")
        return CustomerProvidedEncryptionKey(key_b64, key_hash)

    def put_object(
        self,
        object_key: str,
        data: BinaryIO,
        size: int,
        content_type: str = "application/octet-stream",
        *,
        kms_key_reference: str | None = None,
    ) -> None:
        from azure.storage.blob import ContentSettings

        self.ensure_container()
        cpk = self._customer_provided_key(kms_key_reference)
        blob = self._blob_client(object_key)
        try:
            blob.upload_blob(
                data,
                length=size,
                overwrite=True,
                content_settings=ContentSettings(content_type=content_type),
                cpk=cpk,
            )
        except Exception as exc:
            raise _translate_azure_error(exc, object_key=object_key) from exc

    def put_object_streaming(
        self,
        object_key: str,
        data: BinaryIO,
        *,
        content_type: str = "application/octet-stream",
        part_size: int | None = None,
        kms_key_reference: str | None = None,
    ) -> tuple[int, str]:
        """Stage blocks while hashing; commit once; return ``(size, sha256_hex)``."""
        from azure.storage.blob import BlobBlock, ContentSettings

        self.ensure_container()
        part = part_size or settings.content_upload_part_size_bytes
        if part <= 0:
            raise StorageConfigurationError("part_size must be positive")
        cpk = self._customer_provided_key(kms_key_reference)
        blob = self._blob_client(object_key)
        hasher = hashlib.sha256()
        total = 0
        block_list: list = []
        try:
            while True:
                chunk = data.read(part)
                if not chunk:
                    break
                block_id = base64.b64encode(uuid.uuid4().bytes).decode("ascii")
                blob.stage_block(block_id, chunk, length=len(chunk), cpk=cpk)
                block_list.append(BlobBlock(block_id=block_id))
                hasher.update(chunk)
                total += len(chunk)
            if not block_list:
                # Empty object: upload zero-length blob directly.
                blob.upload_blob(
                    b"",
                    length=0,
                    overwrite=True,
                    content_settings=ContentSettings(content_type=content_type),
                    cpk=cpk,
                )
            else:
                blob.commit_block_list(
                    block_list,
                    content_settings=ContentSettings(content_type=content_type),
                    cpk=cpk,
                )
        except StorageConfigurationError:
            raise
        except Exception as exc:
            raise _translate_azure_error(exc, object_key=object_key) from exc
        return total, hasher.hexdigest()

    def get_presigned_download_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        ttl = (
            expires_seconds
            if expires_seconds is not None
            else settings.content_presign_download_ttl_seconds
        )
        return self._sas_url(object_key, ttl=ttl, read=True, write=False)

    def get_presigned_upload_url(
        self,
        object_key: str,
        expires_seconds: int | None = None,
    ) -> str:
        ttl = (
            expires_seconds
            if expires_seconds is not None
            else settings.content_presign_upload_ttl_seconds
        )
        self.ensure_container()
        return self._sas_url(object_key, ttl=ttl, read=False, write=True)

    def _sas_url(
        self,
        object_key: str,
        *,
        ttl: int,
        read: bool,
        write: bool,
    ) -> str:
        try:
            from azure.storage.blob import BlobSasPermissions, generate_blob_sas
        except ImportError as exc:
            raise StorageConfigurationError(
                f"azure-storage-blob is required for SAS URLs: {exc}"
            ) from exc

        self._require_configured()
        try:
            account_key = self._account_key_for_sas()
            expiry = datetime.now(timezone.utc) + timedelta(seconds=ttl)
            sas = generate_blob_sas(
                account_name=self._account_name,
                container_name=self._container,
                blob_name=object_key,
                account_key=account_key,
                permission=BlobSasPermissions(read=read, write=write, create=write),
                expiry=expiry,
            )
            blob = self._blob_client(object_key)
            # quote blob path segments already handled by SDK url; append SAS.
            base = blob.url
            sep = "&" if "?" in base else "?"
            return f"{base}{sep}{sas}"
        except StorageConfigurationError:
            raise
        except Exception as exc:
            raise _translate_azure_error(exc, object_key=object_key) from exc

    def stat_object(self, object_key: str) -> tuple[int, str | None]:
        blob = self._blob_client(object_key)
        try:
            props = blob.get_blob_properties()
        except Exception as exc:
            raise _translate_azure_error(exc, object_key=object_key) from exc
        size = int(getattr(props, "size", 0) or 0)
        etag = getattr(props, "etag", None)
        if etag is not None:
            etag = str(etag)
        return size, etag

    def iter_object_chunks(
        self,
        object_key: str,
        *,
        chunk_size: int = 8 * 1024 * 1024,
        offset: int = 0,
        length: int | None = None,
    ) -> Iterator[bytes]:
        if chunk_size <= 0:
            raise StorageConfigurationError("chunk_size must be positive")
        if offset < 0:
            raise StorageConfigurationError("offset must be non-negative")
        if length is not None and length < 0:
            raise StorageConfigurationError("length must be non-negative")
        blob = self._blob_client(object_key)
        try:
            props = blob.get_blob_properties()
            total = int(getattr(props, "size", 0) or 0)
            start = offset
            end = total if length is None else min(total, offset + length)
            if start >= total and total > 0:
                return
            pos = start
            while pos < end:
                n = min(chunk_size, end - pos)
                downloader = blob.download_blob(offset=pos, length=n)
                data = downloader.readall()
                if not data:
                    break
                yield data
                pos += len(data)
        except Exception as exc:
            raise _translate_azure_error(exc, object_key=object_key) from exc

    def remove_object(self, object_key: str) -> None:
        blob = self._blob_client(object_key)
        try:
            blob.delete_blob()
        except Exception as exc:
            mapped = _translate_azure_error(exc, object_key=object_key)
            if isinstance(mapped, StorageObjectNotFoundError):
                log.warning("Azure remove_object %s: %s", object_key, exc)
                return
            if isinstance(mapped, StorageAuthorizationError):
                raise mapped from exc
            if isinstance(mapped, StorageConfigurationError):
                raise mapped from exc
            # Soft-success for other service blips (matches S3 warning path).
            log.warning("Azure remove_object %s: %s", object_key, exc)
