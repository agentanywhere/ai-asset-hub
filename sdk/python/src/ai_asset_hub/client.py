"""AI Asset Hub Python SDK client (Phase 5).

Full catalogue API surface covering all seven asset types:
model, dataset, prompt, application, tool, artifact, module.

Each type exposes:
- ``list_{type}s()``    paginated list (returns raw Page dict)
- ``iter_{type}s()``   lazy generator that auto-paginates
- ``get_{type}()``
- ``create_{type}()``
- ``update_{type}()``  PATCH
- ``archive_{type}()`` soft-delete (DELETE)
- ``restore_{type}()`` un-archive (POST /restore)
- ``purge_{type}()``   hard-delete (DELETE /purge)

Types with versions additionally expose:
- ``list_{type}_versions()``
- ``create_{type}_version()``
- ``get_{type}_version()``
- ``delete_{type}_version()``   (draft versions only)
- ``set_{type}_version_lifecycle()``

Types with content routes additionally expose:
- ``upload_{type}_content()``
- ``presign_{type}_upload()`` / ``commit_{type}_upload()`` (models)
- ``presign_{type}_download()``  (GET ``content/download-url``)
- ``download_{type}_content()``  (streams GET ``content/download``)
- ``verify_{type}_content()``
- ``detach_{type}_content()``    (DELETE ``content``; models)

Modules use a bespoke approval workflow; see the ``module_*`` methods.

Backward-compatible aliases are kept for the v0.3 method names.
"""
from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any, Generator, Optional

import httpx

from ._http import RetryTransport


_PAGE_SIZE = 50
_UPLOAD_TIMEOUT = 300.0


class AuthError(Exception):
    """Raised when the hub rejects a request as unauthenticated (HTTP 401)."""

    def __init__(self, message: str, *, status_code: int = 401, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class Client:
    """Thread-safe HTTP client for the AI Asset Hub REST API.

    Creates a single ``httpx.Client`` with a retry transport that
    automatically backs off on 429 and 5xx responses.

    Parameters
    ----------
    base_url:
        Root URL of the hub (no trailing slash).
    api_key:
        ``X-API-Key`` header value.  Mutually exclusive with login-based auth.
    timeout:
        Default request timeout in seconds.
    max_retries:
        How many times to retry transient errors.
    backoff_factor:
        Multiplied by 2**attempt to derive sleep duration.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:9001",
        api_key: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        backoff_factor: float = 1.0,
    ) -> None:
        self.base = base_url.rstrip("/")
        self.api_v1 = f"{self.base}/api/v1"
        self._api_key = api_key
        self._token: Optional[str] = None
        self._timeout = timeout
        self._transport = RetryTransport(
            max_retries=max_retries,
            backoff_factor=backoff_factor,
        )
        self._session: Optional[httpx.Client] = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _client(self, *, upload: bool = False) -> httpx.Client:
        """Return a configured httpx.Client.

        A persistent session is reused for normal requests.  Upload requests
        use a longer timeout but the same retry transport.
        """
        timeout = _UPLOAD_TIMEOUT if upload else self._timeout
        if upload:
            return httpx.Client(timeout=timeout, transport=self._transport)
        if self._session is None or self._session.is_closed:
            self._session = httpx.Client(timeout=timeout, transport=self._transport)
        return self._session

    def _headers(self, *, content_type: str = "application/json") -> dict[str, str]:
        hdrs: dict[str, str] = {"Content-Type": content_type}
        if self._api_key:
            hdrs["X-API-Key"] = self._api_key
        elif self._token:
            hdrs["Authorization"] = f"Bearer {self._token}"
        return hdrs

    def _raise_for_status(self, r: httpx.Response) -> None:
        if r.status_code == 401:
            detail: Any
            try:
                detail = r.json()
            except Exception:
                detail = r.text[:200]
            raise AuthError(
                f"Authentication failed (HTTP 401): {detail}",
                status_code=401,
                body=detail,
            )
        r.raise_for_status()

    def _get(self, path: str, params: dict | None = None) -> Any:
        r = self._client().get(
            f"{self.api_v1}{path}",
            params=params or {},
            headers=self._headers(),
        )
        self._raise_for_status(r)
        return r.json()

    def _post(self, path: str, body: dict | None = None) -> Any:
        r = self._client().post(
            f"{self.api_v1}{path}",
            json=body,
            headers=self._headers(),
        )
        self._raise_for_status(r)
        if r.status_code == 204:
            return None
        return r.json()

    def _patch(self, path: str, body: dict) -> Any:
        r = self._client().patch(
            f"{self.api_v1}{path}",
            json=body,
            headers=self._headers(),
        )
        self._raise_for_status(r)
        return r.json()

    def _post_params(self, path: str, params: dict[str, Any]) -> Any:
        """POST with query parameters and no body (FastAPI scalar params)."""
        r = self._client().post(
            f"{self.api_v1}{path}",
            params=params,
            headers=self._headers(),
        )
        self._raise_for_status(r)
        if r.status_code == 204:
            return None
        return r.json()

    def _delete(self, path: str, params: dict | None = None) -> None:
        r = self._client().delete(
            f"{self.api_v1}{path}",
            params=params or {},
            headers=self._headers(),
        )
        self._raise_for_status(r)

    def _upload_file(self, path: str, file_path: str | Path, replace: bool = False) -> Any:
        fp = Path(file_path)
        if not fp.exists():
            raise FileNotFoundError(str(fp))
        hdrs = self._headers()
        hdrs.pop("Content-Type", None)
        with self._client(upload=True) as cl:
            with fp.open("rb") as fh:
                r = cl.post(
                    f"{self.api_v1}{path}",
                    files={"file": (fp.name, fh, "application/octet-stream")},
                    params={"replace": "true"} if replace else {},
                    headers=hdrs,
                )
            self._raise_for_status(r)
            return r.json()

    def _download_to(
        self,
        path: str,
        dest: str | Path | io.RawIOBase,
    ) -> Path | None:
        """Stream ``GET {api_v1}{path}`` (an authenticated Hub route) to *dest*.

        Streams through the Hub's ``content/download`` route rather than a
        presigned object-store URL, which may name a host only reachable
        inside the deployment. *dest* may be a file path (``str`` / ``Path``)
        or a writable binary stream. Returns the ``Path`` when writing to a
        file, else ``None``.
        """
        hdrs = self._headers()
        hdrs.pop("Content-Type", None)
        with self._client(upload=True) as cl:
            with cl.stream("GET", f"{self.api_v1}{path}", headers=hdrs) as r:
                if r.status_code >= 400:
                    r.read()
                self._raise_for_status(r)
                if isinstance(dest, (str, Path)):
                    out_path = Path(dest)
                    with out_path.open("wb") as fh:
                        for chunk in r.iter_bytes(chunk_size=65536):
                            fh.write(chunk)
                    return out_path
                for chunk in r.iter_bytes(chunk_size=65536):
                    dest.write(chunk)
                return None

    def _iter_pages(self, path: str, params: dict) -> Generator[dict, None, None]:
        """Yield each raw item from all pages of a list endpoint."""
        skip = params.pop("skip", 0)
        limit = params.get("limit", _PAGE_SIZE)
        while True:
            page = self._get(path, params={**params, "skip": skip, "limit": limit})
            if isinstance(page, dict):
                items = page.get("items", [])
                total = page.get("total", None)
            else:
                items = page if isinstance(page, list) else []
                total = None
            if not isinstance(items, list):
                items = []
            yield from items
            skip += len(items)
            if len(items) < limit:
                break
            if total is not None and skip >= total:
                break

    def close(self) -> None:
        """Close the underlying HTTP session."""
        if self._session and not self._session.is_closed:
            self._session.close()
            self._session = None

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def login(self, email: str, password: str) -> dict[str, Any]:
        """Authenticate with email/password; stores the access token internally."""
        r = httpx.Client(timeout=self._timeout).post(
            f"{self.api_v1}/auth/login",
            data={"username": email, "password": password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        r.raise_for_status()
        data = r.json()
        self._token = data.get("access_token")
        return data

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        q: Optional[str] = None,
        asset_type: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        semantic: bool = False,
        limit: int = 50,
    ) -> list[dict]:
        """Global cross-type asset search."""
        params: dict[str, Any] = {"limit": limit}
        if q:
            params["q"] = q
        if asset_type:
            params["asset_type"] = asset_type
        if owner:
            params["owner"] = owner
        if tag:
            params["tag"] = tag
        if semantic:
            params["semantic"] = "true"
        return self._get("/search", params)

    # ------------------------------------------------------------------
    # Saved searches
    # ------------------------------------------------------------------

    def get_saved_searches(self) -> list[dict]:
        return self._get("/saved-searches")

    def create_saved_search(
        self,
        name: str,
        *,
        params: dict[str, Any],
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name, "params": params}
        body.update(extra)
        return self._post("/saved-searches", body)

    def delete_saved_search(self, saved_search_id: str) -> None:
        self._delete(f"/saved-searches/{saved_search_id}")

    # ------------------------------------------------------------------
    # Generic helpers for the seven catalogue types
    # ------------------------------------------------------------------

    def _list_assets(self, prefix: str, **kwargs: Any) -> dict:
        params: dict[str, Any] = {k: v for k, v in kwargs.items() if v is not None}
        return self._get(f"/{prefix}", params)

    def _iter_assets(self, prefix: str, **kwargs: Any) -> Generator[dict, None, None]:
        params: dict[str, Any] = {k: v for k, v in kwargs.items() if v is not None}
        yield from self._iter_pages(f"/{prefix}", params)

    def _list_versions(self, prefix: str, asset_id: str, *, skip: int = 0, limit: int = 50) -> dict:
        return self._get(f"/{prefix}/{asset_id}/versions", {"skip": skip, "limit": limit})

    def _iter_versions(self, prefix: str, asset_id: str) -> Generator[dict, None, None]:
        yield from self._iter_pages(f"/{prefix}/{asset_id}/versions", {})

    # ------------------------------------------------------------------
    # MODEL
    # ------------------------------------------------------------------

    def list_models(
        self,
        *,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
        q: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict:
        """Return a Page envelope for models."""
        return self._list_assets(
            "models", skip=skip, limit=limit, q=q, owner=owner, tag=tag, archived=archived
        )

    def iter_models(self, **kwargs: Any) -> Generator[dict, None, None]:
        """Lazily yield every model, auto-paginating."""
        yield from self._iter_assets("models", **kwargs)

    def get_model(self, model_id: str) -> dict:
        return self._get(f"/models/{model_id}")

    def create_model(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        license: Optional[str] = None,
        tags: Optional[list[str]] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if license is not None:
            body["license"] = license
        if tags is not None:
            body["tags"] = tags
        body.update(extra)
        return self._post("/models", body)

    def update_model(self, model_id: str, **fields: Any) -> dict:
        return self._patch(f"/models/{model_id}", fields)

    def archive_model(self, model_id: str, reason: Optional[str] = None) -> None:
        params = {"reason": reason} if reason else {}
        self._delete(f"/models/{model_id}", params)

    def restore_model(self, model_id: str) -> dict:
        return self._post(f"/models/{model_id}/restore")

    def purge_model(self, model_id: str) -> None:
        self._delete(f"/models/{model_id}/purge")

    def list_model_versions(
        self, model_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE
    ) -> dict:
        return self._list_versions("models", model_id, skip=skip, limit=limit)

    def iter_model_versions(self, model_id: str) -> Generator[dict, None, None]:
        yield from self._iter_versions("models", model_id)

    def get_model_version(self, model_id: str, version_id: str) -> dict:
        return self._get(f"/models/{model_id}/versions/{version_id}")

    def create_model_version(
        self,
        model_id: str,
        version: str,
        framework: Optional[str] = None,
        task: Optional[str] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"version": version}
        if framework is not None:
            body["framework"] = framework
        if task is not None:
            body["task"] = task
        body.update(extra)
        return self._post(f"/models/{model_id}/versions", body)

    def delete_model_version(self, model_id: str, version_id: str) -> None:
        self._delete(f"/models/{model_id}/versions/{version_id}")

    def set_model_version_lifecycle(
        self, model_id: str, version_id: str, status: str
    ) -> dict:
        return self._post(
            f"/models/{model_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    def upload_model_content(
        self, model_id: str, version_id: str, file_path: str | Path, replace: bool = False
    ) -> dict:
        return self._upload_file(
            f"/models/{model_id}/versions/{version_id}/content/upload",
            file_path,
            replace=replace,
        )

    def presign_model_upload(
        self, model_id: str, version_id: str, filename: str = "blob.bin", replace: bool = False
    ) -> dict:
        """Reserve a presigned PUT URL. Returns ``upload_url``, ``object_key``,
        ``expires_seconds``. PUT the bytes, then call :meth:`commit_model_upload`."""
        params: dict[str, Any] = {"filename": filename}
        if replace:
            params["replace"] = "true"
        return self._post_params(
            f"/models/{model_id}/versions/{version_id}/content/presign-upload", params
        )

    def commit_model_upload(
        self,
        model_id: str,
        version_id: str,
        object_key: str,
        *,
        checksum_sha256: Optional[str] = None,
        content_type: Optional[str] = None,
        expected_size: Optional[int] = None,
    ) -> dict:
        """Finish a presigned upload: the Hub checks the object and records it."""
        body: dict[str, Any] = {"object_key": object_key}
        if checksum_sha256 is not None:
            body["checksum_sha256"] = checksum_sha256
        if content_type is not None:
            body["content_type"] = content_type
        if expected_size is not None:
            body["expected_size"] = expected_size
        return self._post(f"/models/{model_id}/versions/{version_id}/content/commit", body)

    def presign_model_download(self, model_id: str, version_id: str) -> dict:
        """Return ``{"url": ...}``, a presigned GET URL for the uploaded bytes."""
        return self._get(f"/models/{model_id}/versions/{version_id}/content/download-url")

    def download_model_content(
        self,
        model_id: str,
        version_id: str,
        dest: str | Path | io.RawIOBase,
    ) -> Path | None:
        """Stream the uploaded bytes through the Hub API to *dest*."""
        return self._download_to(
            f"/models/{model_id}/versions/{version_id}/content/download", dest
        )

    def verify_model_content(self, model_id: str, version_id: str) -> dict:
        return self._post(f"/models/{model_id}/versions/{version_id}/content/verify")

    def detach_model_content(self, model_id: str, version_id: str) -> None:
        """Remove the version's content (and the stored object). Returns None (HTTP 204)."""
        self._delete(f"/models/{model_id}/versions/{version_id}/content")

    # Backward-compat aliases
    def get_models(self, skip: int = 0, limit: int = _PAGE_SIZE) -> list[dict]:
        page = self.list_models(skip=skip, limit=limit)
        return page.get("items", page) if isinstance(page, dict) else page

    # ------------------------------------------------------------------
    # DATASET
    # ------------------------------------------------------------------

    def list_datasets(
        self,
        *,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
        q: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict:
        return self._list_assets(
            "datasets", skip=skip, limit=limit, q=q, owner=owner, tag=tag, archived=archived
        )

    def iter_datasets(self, **kwargs: Any) -> Generator[dict, None, None]:
        yield from self._iter_assets("datasets", **kwargs)

    def get_dataset(self, dataset_id: str) -> dict:
        return self._get(f"/datasets/{dataset_id}")

    def create_dataset(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[list[str]] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if tags is not None:
            body["tags"] = tags
        body.update(extra)
        return self._post("/datasets", body)

    def update_dataset(self, dataset_id: str, **fields: Any) -> dict:
        return self._patch(f"/datasets/{dataset_id}", fields)

    def archive_dataset(self, dataset_id: str, reason: Optional[str] = None) -> None:
        self._delete(f"/datasets/{dataset_id}", {"reason": reason} if reason else {})

    def restore_dataset(self, dataset_id: str) -> dict:
        return self._post(f"/datasets/{dataset_id}/restore")

    def purge_dataset(self, dataset_id: str) -> None:
        self._delete(f"/datasets/{dataset_id}/purge")

    def list_dataset_versions(
        self, dataset_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE
    ) -> dict:
        return self._list_versions("datasets", dataset_id, skip=skip, limit=limit)

    def iter_dataset_versions(self, dataset_id: str) -> Generator[dict, None, None]:
        yield from self._iter_versions("datasets", dataset_id)

    def get_dataset_version(self, dataset_id: str, version_id: str) -> dict:
        return self._get(f"/datasets/{dataset_id}/versions/{version_id}")

    def create_dataset_version(
        self,
        dataset_id: str,
        version: str,
        **extra: Any,
    ) -> dict:
        return self._post(f"/datasets/{dataset_id}/versions", {"version": version, **extra})

    def delete_dataset_version(self, dataset_id: str, version_id: str) -> None:
        self._delete(f"/datasets/{dataset_id}/versions/{version_id}")

    def set_dataset_version_lifecycle(
        self, dataset_id: str, version_id: str, status: str
    ) -> dict:
        return self._post(
            f"/datasets/{dataset_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    # Backward-compat aliases
    def get_datasets(self, skip: int = 0, limit: int = _PAGE_SIZE) -> list[dict]:
        page = self.list_datasets(skip=skip, limit=limit)
        return page.get("items", page) if isinstance(page, dict) else page

    # ------------------------------------------------------------------
    # PROMPT
    # ------------------------------------------------------------------

    def list_prompts(
        self,
        *,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
        q: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict:
        return self._list_assets(
            "prompts", skip=skip, limit=limit, q=q, owner=owner, tag=tag, archived=archived
        )

    def iter_prompts(self, **kwargs: Any) -> Generator[dict, None, None]:
        yield from self._iter_assets("prompts", **kwargs)

    def get_prompt(self, prompt_id: str) -> dict:
        return self._get(f"/prompts/{prompt_id}")

    def create_prompt(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[list[str]] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if tags is not None:
            body["tags"] = tags
        body.update(extra)
        return self._post("/prompts", body)

    def update_prompt(self, prompt_id: str, **fields: Any) -> dict:
        return self._patch(f"/prompts/{prompt_id}", fields)

    def archive_prompt(self, prompt_id: str, reason: Optional[str] = None) -> None:
        self._delete(f"/prompts/{prompt_id}", {"reason": reason} if reason else {})

    def restore_prompt(self, prompt_id: str) -> dict:
        return self._post(f"/prompts/{prompt_id}/restore")

    def purge_prompt(self, prompt_id: str) -> None:
        self._delete(f"/prompts/{prompt_id}/purge")

    def list_prompt_versions(
        self, prompt_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE
    ) -> dict:
        return self._list_versions("prompts", prompt_id, skip=skip, limit=limit)

    def iter_prompt_versions(self, prompt_id: str) -> Generator[dict, None, None]:
        yield from self._iter_versions("prompts", prompt_id)

    def get_prompt_version(self, prompt_id: str, version_id: str) -> dict:
        return self._get(f"/prompts/{prompt_id}/versions/{version_id}")

    def create_prompt_version(
        self,
        prompt_id: str,
        version: str,
        template: Optional[str] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"version": version}
        if template is not None:
            body["template"] = template
        body.update(extra)
        return self._post(f"/prompts/{prompt_id}/versions", body)

    def delete_prompt_version(self, prompt_id: str, version_id: str) -> None:
        self._delete(f"/prompts/{prompt_id}/versions/{version_id}")

    def set_prompt_version_lifecycle(
        self, prompt_id: str, version_id: str, status: str
    ) -> dict:
        return self._post(
            f"/prompts/{prompt_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    # Backward-compat aliases
    def get_prompts(self, skip: int = 0, limit: int = _PAGE_SIZE) -> list[dict]:
        page = self.list_prompts(skip=skip, limit=limit)
        return page.get("items", page) if isinstance(page, dict) else page

    # ------------------------------------------------------------------
    # APPLICATION
    # ------------------------------------------------------------------

    def list_applications(
        self,
        *,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
        q: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict:
        return self._list_assets(
            "applications", skip=skip, limit=limit, q=q, owner=owner, tag=tag, archived=archived
        )

    def iter_applications(self, **kwargs: Any) -> Generator[dict, None, None]:
        yield from self._iter_assets("applications", **kwargs)

    def get_application(self, application_id: str) -> dict:
        return self._get(f"/applications/{application_id}")

    def create_application(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[list[str]] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if tags is not None:
            body["tags"] = tags
        body.update(extra)
        return self._post("/applications", body)

    def update_application(self, application_id: str, **fields: Any) -> dict:
        return self._patch(f"/applications/{application_id}", fields)

    def archive_application(self, application_id: str, reason: Optional[str] = None) -> None:
        self._delete(f"/applications/{application_id}", {"reason": reason} if reason else {})

    def restore_application(self, application_id: str) -> dict:
        return self._post(f"/applications/{application_id}/restore")

    def purge_application(self, application_id: str) -> None:
        self._delete(f"/applications/{application_id}/purge")

    def list_application_versions(
        self, application_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE
    ) -> dict:
        return self._list_versions("applications", application_id, skip=skip, limit=limit)

    def iter_application_versions(self, application_id: str) -> Generator[dict, None, None]:
        yield from self._iter_versions("applications", application_id)

    def get_application_version(self, application_id: str, version_id: str) -> dict:
        return self._get(f"/applications/{application_id}/versions/{version_id}")

    def create_application_version(
        self, application_id: str, version: str, **extra: Any
    ) -> dict:
        return self._post(f"/applications/{application_id}/versions", {"version": version, **extra})

    def delete_application_version(self, application_id: str, version_id: str) -> None:
        self._delete(f"/applications/{application_id}/versions/{version_id}")

    def set_application_version_lifecycle(
        self, application_id: str, version_id: str, status: str
    ) -> dict:
        return self._post(
            f"/applications/{application_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    def upload_application_content(
        self,
        application_id: str,
        version_id: str,
        file_path: str | Path,
        replace: bool = False,
    ) -> dict:
        return self._upload_file(
            f"/applications/{application_id}/versions/{version_id}/content/upload",
            file_path,
            replace=replace,
        )

    def presign_application_download(self, application_id: str, version_id: str) -> dict:
        """Return ``{"url": ...}``, a presigned GET URL for the uploaded bytes."""
        return self._get(f"/applications/{application_id}/versions/{version_id}/content/download-url")

    def download_application_content(
        self,
        application_id: str,
        version_id: str,
        dest: str | Path | io.RawIOBase,
    ) -> Path | None:
        """Stream the uploaded bytes through the Hub API to *dest*."""
        return self._download_to(
            f"/applications/{application_id}/versions/{version_id}/content/download", dest
        )

    def verify_application_content(self, application_id: str, version_id: str) -> dict:
        return self._post(
            f"/applications/{application_id}/versions/{version_id}/content/verify"
        )

    # ------------------------------------------------------------------
    # TOOL
    # ------------------------------------------------------------------

    def list_tools(
        self,
        *,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
        q: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict:
        return self._list_assets(
            "tools", skip=skip, limit=limit, q=q, owner=owner, tag=tag, archived=archived
        )

    def iter_tools(self, **kwargs: Any) -> Generator[dict, None, None]:
        yield from self._iter_assets("tools", **kwargs)

    def get_tool(self, tool_id: str) -> dict:
        return self._get(f"/tools/{tool_id}")

    def create_tool(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[list[str]] = None,
        type: Optional[str] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if tags is not None:
            body["tags"] = tags
        if type is not None:
            body["type"] = type
        body.update(extra)
        return self._post("/tools", body)

    def update_tool(self, tool_id: str, **fields: Any) -> dict:
        return self._patch(f"/tools/{tool_id}", fields)

    def archive_tool(self, tool_id: str, reason: Optional[str] = None) -> None:
        self._delete(f"/tools/{tool_id}", {"reason": reason} if reason else {})

    def restore_tool(self, tool_id: str) -> dict:
        return self._post(f"/tools/{tool_id}/restore")

    def purge_tool(self, tool_id: str) -> None:
        self._delete(f"/tools/{tool_id}/purge")

    def list_tool_versions(
        self, tool_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE
    ) -> dict:
        return self._list_versions("tools", tool_id, skip=skip, limit=limit)

    def iter_tool_versions(self, tool_id: str) -> Generator[dict, None, None]:
        yield from self._iter_versions("tools", tool_id)

    def get_tool_version(self, tool_id: str, version_id: str) -> dict:
        return self._get(f"/tools/{tool_id}/versions/{version_id}")

    def create_tool_version(self, tool_id: str, version: str, **extra: Any) -> dict:
        return self._post(f"/tools/{tool_id}/versions", {"version": version, **extra})

    def delete_tool_version(self, tool_id: str, version_id: str) -> None:
        self._delete(f"/tools/{tool_id}/versions/{version_id}")

    def set_tool_version_lifecycle(self, tool_id: str, version_id: str, status: str) -> dict:
        return self._post(
            f"/tools/{tool_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    def upload_tool_content(
        self,
        tool_id: str,
        version_id: str,
        file_path: str | Path,
        replace: bool = False,
    ) -> dict:
        return self._upload_file(
            f"/tools/{tool_id}/versions/{version_id}/content/upload",
            file_path,
            replace=replace,
        )

    def presign_tool_download(self, tool_id: str, version_id: str) -> dict:
        """Return ``{"url": ...}``, a presigned GET URL for the uploaded bytes."""
        return self._get(f"/tools/{tool_id}/versions/{version_id}/content/download-url")

    def download_tool_content(
        self,
        tool_id: str,
        version_id: str,
        dest: str | Path | io.RawIOBase,
    ) -> Path | None:
        """Stream the uploaded bytes through the Hub API to *dest*."""
        return self._download_to(
            f"/tools/{tool_id}/versions/{version_id}/content/download", dest
        )

    def verify_tool_content(self, tool_id: str, version_id: str) -> dict:
        return self._post(f"/tools/{tool_id}/versions/{version_id}/content/verify")

    # ------------------------------------------------------------------
    # ARTIFACT
    # ------------------------------------------------------------------

    def list_artifacts(
        self,
        *,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
        q: Optional[str] = None,
        owner: Optional[str] = None,
        tag: Optional[str] = None,
        archived: Optional[bool] = None,
    ) -> dict:
        return self._list_assets(
            "artifacts", skip=skip, limit=limit, q=q, owner=owner, tag=tag, archived=archived
        )

    def iter_artifacts(self, **kwargs: Any) -> Generator[dict, None, None]:
        yield from self._iter_assets("artifacts", **kwargs)

    def get_artifact(self, artifact_id: str) -> dict:
        return self._get(f"/artifacts/{artifact_id}")

    def create_artifact(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[list[str]] = None,
        type: Optional[str] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if tags is not None:
            body["tags"] = tags
        if type is not None:
            body["type"] = type
        body.update(extra)
        return self._post("/artifacts", body)

    def update_artifact(self, artifact_id: str, **fields: Any) -> dict:
        return self._patch(f"/artifacts/{artifact_id}", fields)

    def archive_artifact(self, artifact_id: str, reason: Optional[str] = None) -> None:
        self._delete(f"/artifacts/{artifact_id}", {"reason": reason} if reason else {})

    def restore_artifact(self, artifact_id: str) -> dict:
        return self._post(f"/artifacts/{artifact_id}/restore")

    def purge_artifact(self, artifact_id: str) -> None:
        self._delete(f"/artifacts/{artifact_id}/purge")

    def list_artifact_versions(
        self, artifact_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE
    ) -> dict:
        return self._list_versions("artifacts", artifact_id, skip=skip, limit=limit)

    def iter_artifact_versions(self, artifact_id: str) -> Generator[dict, None, None]:
        yield from self._iter_versions("artifacts", artifact_id)

    def get_artifact_version(self, artifact_id: str, version_id: str) -> dict:
        return self._get(f"/artifacts/{artifact_id}/versions/{version_id}")

    def create_artifact_version(self, artifact_id: str, version: str, **extra: Any) -> dict:
        return self._post(f"/artifacts/{artifact_id}/versions", {"version": version, **extra})

    def delete_artifact_version(self, artifact_id: str, version_id: str) -> None:
        self._delete(f"/artifacts/{artifact_id}/versions/{version_id}")

    def set_artifact_version_lifecycle(
        self, artifact_id: str, version_id: str, status: str
    ) -> dict:
        return self._post(
            f"/artifacts/{artifact_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    def upload_artifact_content(
        self,
        artifact_id: str,
        version_id: str,
        file_path: str | Path,
        replace: bool = False,
    ) -> dict:
        return self._upload_file(
            f"/artifacts/{artifact_id}/versions/{version_id}/content/upload",
            file_path,
            replace=replace,
        )

    def presign_artifact_download(self, artifact_id: str, version_id: str) -> dict:
        """Return ``{"url": ...}``, a presigned GET URL for the uploaded bytes."""
        return self._get(f"/artifacts/{artifact_id}/versions/{version_id}/content/download-url")

    def download_artifact_content(
        self,
        artifact_id: str,
        version_id: str,
        dest: str | Path | io.RawIOBase,
    ) -> Path | None:
        """Stream the uploaded bytes through the Hub API to *dest*."""
        return self._download_to(
            f"/artifacts/{artifact_id}/versions/{version_id}/content/download", dest
        )

    def verify_artifact_content(self, artifact_id: str, version_id: str) -> dict:
        return self._post(f"/artifacts/{artifact_id}/versions/{version_id}/content/verify")

    # Backward-compat aliases
    def get_artifacts(self, skip: int = 0, limit: int = _PAGE_SIZE) -> list[dict]:
        page = self.list_artifacts(skip=skip, limit=limit)
        return page.get("items", page) if isinstance(page, dict) else page

    # ------------------------------------------------------------------
    # MODULE (internal module hub with approval workflow)
    # ------------------------------------------------------------------

    def list_modules(
        self,
        q: Optional[str] = None,
        org_scope: Optional[str] = None,
        project_scope: Optional[str] = None,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
    ) -> dict:
        params: dict[str, Any] = {"skip": skip, "limit": limit}
        if q:
            params["q"] = q
        if org_scope:
            params["org_scope"] = org_scope
        if project_scope:
            params["project_scope"] = project_scope
        return self._get("/modules", params)

    def iter_modules(self, **kwargs: Any) -> Generator[dict, None, None]:
        yield from self._iter_assets("modules", **kwargs)

    def get_module(self, module_id: str) -> dict:
        return self._get(f"/modules/{module_id}")

    def create_module(
        self,
        name: str,
        description: Optional[str] = None,
        owner: Optional[str] = None,
        tags: Optional[list[str]] = None,
        org_scope: Optional[str] = None,
        project_scope: Optional[str] = None,
        **extra: Any,
    ) -> dict:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        if owner is not None:
            body["owner"] = owner
        if tags is not None:
            body["tags"] = tags
        if org_scope is not None:
            body["org_scope"] = org_scope
        if project_scope is not None:
            body["project_scope"] = project_scope
        body.update(extra)
        return self._post("/modules", body)

    def update_module(self, module_id: str, **fields: Any) -> dict:
        return self._patch(f"/modules/{module_id}", fields)

    def archive_module(self, module_id: str, reason: Optional[str] = None) -> None:
        self._delete(f"/modules/{module_id}", {"reason": reason} if reason else {})

    def restore_module(self, module_id: str) -> dict:
        return self._post(f"/modules/{module_id}/restore")

    def purge_module(self, module_id: str) -> None:
        self._delete(f"/modules/{module_id}/purge")

    def list_module_versions(self, module_id: str, *, skip: int = 0, limit: int = _PAGE_SIZE) -> dict:
        return self._get(f"/modules/{module_id}/versions", {"skip": skip, "limit": limit})

    def get_module_version(self, module_id: str, version_id: str) -> dict:
        return self._get(f"/modules/{module_id}/versions/{version_id}")

    def publish_module_version(
        self,
        module_id: str,
        version: str,
        changelog: Optional[str] = None,
        compatibility: Optional[dict[str, Any]] = None,
        dependencies: Optional[list[dict[str, Any]]] = None,
    ) -> dict:
        body: dict[str, Any] = {"version": version}
        if changelog is not None:
            body["changelog"] = changelog
        if compatibility is not None:
            body["compatibility"] = compatibility
        if dependencies is not None:
            body["dependencies"] = dependencies
        return self._post(f"/modules/{module_id}/versions", body)

    def delete_module_version(self, module_id: str, version_id: str) -> None:
        self._delete(f"/modules/{module_id}/versions/{version_id}")

    def set_module_version_lifecycle(
        self, module_id: str, version_id: str, status: str
    ) -> dict:
        return self._post(
            f"/modules/{module_id}/versions/{version_id}/lifecycle", {"status": status}
        )

    def create_module_version(self, module_id: str, version: str, **extra: Any) -> dict:
        """Create a module version (same route as :meth:`publish_module_version`;
        extra fields such as ``changelog`` pass through)."""
        return self._post(f"/modules/{module_id}/versions", {"version": version, **extra})

    def upload_module_package(
        self, module_id: str, version_id: str, file_path: str | Path
    ) -> dict:
        return self._upload_file(
            f"/modules/{module_id}/versions/{version_id}/upload", file_path
        )

    def approve_module_version(self, module_id: str, version_id: str) -> dict:
        return self._post(f"/modules/{module_id}/versions/{version_id}/approve")

    def reject_module_version(
        self, module_id: str, version_id: str, reason: Optional[str] = None
    ) -> dict:
        return self._post(
            f"/modules/{module_id}/versions/{version_id}/reject",
            {"reason": reason} if reason else {},
        )

    # Backward-compat aliases
    def get_modules(
        self,
        q: Optional[str] = None,
        org_scope: Optional[str] = None,
        project_scope: Optional[str] = None,
        skip: int = 0,
        limit: int = _PAGE_SIZE,
    ) -> list[dict]:
        page = self.list_modules(
            q=q, org_scope=org_scope, project_scope=project_scope, skip=skip, limit=limit
        )
        return page.get("items", page) if isinstance(page, dict) else page
