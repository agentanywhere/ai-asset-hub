"""ahub CLI (Phase 5) - AI Asset Hub command-line interface.

Usage::

    ahub [--profile PROFILE] [--base-url URL] [--api-key KEY] [--output json|table|yaml] \\
         <resource> <action> [args...]

Resources: model, dataset, prompt, application, tool, artifact, module, search

Actions (per resource):
  list      List assets (paginated)
  get       Get a single asset by ID
  create    Create a new asset
  update    Patch fields on an existing asset
  archive   Soft-delete (reversible)
  restore   Un-archive a soft-deleted asset
  purge     Hard-delete (irreversible, admin only)
  versions  List versions of an asset
  version-get <id> <vid>     Get a specific version
  version-create <id> ...    Create a new version
  version-delete <id> <vid>  Delete a draft version
  version-lifecycle <id> <vid> --status S  Transition lifecycle status
  content-upload <id> <vid> --file PATH    Upload file content
  content-download <id> <vid> --dest PATH  Download file content
  content-verify <id> <vid>               Verify content checksum

Module-specific actions:
  version-publish <id> --version V [--changelog C]
  version-upload <id> <vid> --file PATH
  version-approve <id> <vid>
  version-reject <id> <vid> [--reason R]

Shell completion (bash/zsh)::

    pip install "ai-asset-hub[completion]"
    # bash:
    activate-global-python-argcomplete --dest ~/.bash_completion.d
    # zsh:
    eval "$(register-python-argcomplete ahub)"
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from typing import Any

from ._config import resolve_client_args
from ._output import render
from .client import Client


# ---------------------------------------------------------------------------
# Argument helpers
# ---------------------------------------------------------------------------

def _add_list_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--limit", type=int, default=50, metavar="N")
    p.add_argument("--skip", type=int, default=0, metavar="N")
    p.add_argument("-q", "--query", dest="q", metavar="Q", help="Filter by name / keyword")
    p.add_argument("--owner", metavar="OWNER")
    p.add_argument("--tag", metavar="TAG")
    p.add_argument("--archived", action="store_true", default=None, help="Include archived assets")


def _add_create_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--name", required=True)
    p.add_argument("--description", "-d")
    p.add_argument("--owner")
    p.add_argument("--tags", help="Comma-separated tags")
    p.add_argument("--license")


def _tags_list(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    return [t.strip() for t in raw.split(",") if t.strip()]


def _kv_pairs(raw: list[str] | None) -> dict[str, Any]:
    """Parse ``key=value`` pairs from a list of strings."""
    out: dict[str, Any] = {}
    for item in raw or []:
        if "=" not in item:
            continue
        k, _, v = item.partition("=")
        try:
            out[k.strip()] = json.loads(v)
        except (json.JSONDecodeError, ValueError):
            out[k.strip()] = v
    return out


# ---------------------------------------------------------------------------
# Resource sub-parser builder
# ---------------------------------------------------------------------------

_CONTENT_TYPES = {"model", "application", "tool", "artifact"}
# Version lifecycle targets the API accepts (app.core.content_block.LIFECYCLE_TRANSITIONS).
LIFECYCLE_STATUSES = ("published", "deprecated", "retired")
_VERSION_TYPES = {"model", "dataset", "prompt", "application", "tool", "artifact", "module"}


def _build_resource_parser(sub: argparse._SubParsersAction, resource: str) -> None:
    """Attach all standard actions as sub-sub-parsers for a single resource."""
    p = sub.add_parser(resource, help=f"Manage {resource}s")
    actions = p.add_subparsers(dest="action", required=True)

    # list
    pl = actions.add_parser("list", help=f"List {resource}s")
    _add_list_args(pl)

    # get
    pg = actions.add_parser("get", help=f"Get a {resource} by ID")
    pg.add_argument("id")

    # create
    pc = actions.add_parser("create", help=f"Create a {resource}")
    _add_create_args(pc)
    pc.add_argument("--set", dest="extra", action="append", metavar="key=value",
                    help="Extra fields as key=value (JSON values accepted)")

    # update
    pu = actions.add_parser("update", help=f"Update (PATCH) a {resource}")
    pu.add_argument("id")
    pu.add_argument("--set", dest="extra", action="append", metavar="key=value",
                    help="Fields to update as key=value")

    # archive
    pa = actions.add_parser("archive", help=f"Archive (soft-delete) a {resource}")
    pa.add_argument("id")
    pa.add_argument("--reason", "-r")

    # restore
    pr = actions.add_parser("restore", help=f"Restore an archived {resource}")
    pr.add_argument("id")

    # purge
    pp = actions.add_parser("purge", help=f"Permanently delete a {resource} (admin only)")
    pp.add_argument("id")

    if resource in _VERSION_TYPES:
        _build_version_subparsers(actions, resource)

    if resource in _CONTENT_TYPES:
        _build_content_subparsers(actions, resource)


def _build_version_subparsers(actions: argparse._SubParsersAction, resource: str) -> None:
    # versions (list)
    pv = actions.add_parser("versions", help=f"List {resource} versions")
    pv.add_argument("id")
    pv.add_argument("--limit", type=int, default=50)
    pv.add_argument("--skip", type=int, default=0)

    # version-get
    pvg = actions.add_parser("version-get", help=f"Get a single {resource} version")
    pvg.add_argument("id")
    pvg.add_argument("version_id")

    # version-create
    pvc = actions.add_parser("version-create", help=f"Create a {resource} version")
    pvc.add_argument("id")
    pvc.add_argument("--version", "-v", required=True, metavar="VER")
    pvc.add_argument("--framework")
    pvc.add_argument("--task")
    pvc.add_argument("--template", help="Prompt template text (prompts only)")
    pvc.add_argument("--changelog")
    pvc.add_argument("--set", dest="extra", action="append", metavar="key=value")

    # version-delete
    pvd = actions.add_parser("version-delete", help=f"Delete a draft {resource} version")
    pvd.add_argument("id")
    pvd.add_argument("version_id")

    # version-lifecycle
    pvl = actions.add_parser("version-lifecycle", help=f"Transition a {resource} version lifecycle")
    pvl.add_argument("id")
    pvl.add_argument("version_id")
    pvl.add_argument("--status", "-s", required=True,
                     choices=list(LIFECYCLE_STATUSES),
                     help="Target status. The API allows draft->published, "
                          "published->deprecated, deprecated->published|retired.")

    if resource == "module":
        _build_module_version_subparsers(actions)


def _build_module_version_subparsers(actions: argparse._SubParsersAction) -> None:
    # version-publish (module-specific)
    pvp = actions.add_parser("version-publish", help="Publish a module version (pending approval)")
    pvp.add_argument("id")
    pvp.add_argument("--version", "-v", required=True)
    pvp.add_argument("--changelog")

    # version-upload
    pvu = actions.add_parser("version-upload", help="Upload a module package")
    pvu.add_argument("id")
    pvu.add_argument("version_id")
    pvu.add_argument("--file", "-f", required=True, metavar="PATH")

    # version-approve
    pvap = actions.add_parser("version-approve", help="Approve a module version (admin)")
    pvap.add_argument("id")
    pvap.add_argument("version_id")

    # version-reject
    pvrj = actions.add_parser("version-reject", help="Reject a module version (admin)")
    pvrj.add_argument("id")
    pvrj.add_argument("version_id")
    pvrj.add_argument("--reason")


def _build_content_subparsers(actions: argparse._SubParsersAction, resource: str) -> None:
    # content-upload
    pcu = actions.add_parser("content-upload", help=f"Upload file content to a {resource} version")
    pcu.add_argument("id")
    pcu.add_argument("version_id")
    pcu.add_argument("--file", "-f", required=True, metavar="PATH")
    pcu.add_argument("--replace", action="store_true")

    # content-download
    pcd = actions.add_parser(
        "content-download", help=f"Download file content from a {resource} version"
    )
    pcd.add_argument("id")
    pcd.add_argument("version_id")
    pcd.add_argument("--dest", "-o", required=True, metavar="PATH")

    # content-verify
    pcv = actions.add_parser("content-verify", help=f"Verify content checksum for a {resource} version")
    pcv.add_argument("id")
    pcv.add_argument("version_id")


# ---------------------------------------------------------------------------
# Dispatch helpers
# ---------------------------------------------------------------------------

def _handle_list(client: Client, resource: str, args: argparse.Namespace) -> Any:
    method = getattr(client, f"list_{resource}s", None)
    if method is None:
        return None
    kwargs: dict[str, Any] = {
        "skip": args.skip,
        "limit": args.limit,
    }
    if hasattr(args, "q") and args.q:
        kwargs["q"] = args.q
    if hasattr(args, "owner") and args.owner:
        kwargs["owner"] = args.owner
    if hasattr(args, "tag") and args.tag:
        kwargs["tag"] = args.tag
    if hasattr(args, "archived") and args.archived:
        kwargs["archived"] = True
    return method(**kwargs)


def _handle_versions(client: Client, resource: str, args: argparse.Namespace) -> Any:
    method = getattr(client, f"list_{resource}_versions", None)
    if method is None:
        return None
    return method(args.id, skip=args.skip, limit=args.limit)


def _handle_version_create(client: Client, resource: str, args: argparse.Namespace) -> Any:
    extra = _kv_pairs(getattr(args, "extra", None))
    kwargs: dict[str, Any] = {"version": args.version, **extra}
    if hasattr(args, "framework") and args.framework:
        kwargs["framework"] = args.framework
    if hasattr(args, "task") and args.task:
        kwargs["task"] = args.task
    if hasattr(args, "template") and args.template:
        kwargs["template"] = args.template
    if hasattr(args, "changelog") and args.changelog:
        kwargs["changelog"] = args.changelog
    method = getattr(client, f"create_{resource}_version")
    return method(args.id, **kwargs)


def _handle_content_upload(client: Client, resource: str, args: argparse.Namespace) -> Any:
    method = getattr(client, f"upload_{resource}_content")
    return method(args.id, args.version_id, args.file, replace=getattr(args, "replace", False))


def _handle_content_download(client: Client, resource: str, args: argparse.Namespace) -> Any:
    method = getattr(client, f"download_{resource}_content", None)
    if method is None:
        # Fall back to presign + notify
        presign = getattr(client, f"presign_{resource}_download", None)
        if presign:
            result = presign(args.id, args.version_id)
            return result
        return {"error": "download not supported for this type"}
    path = method(args.id, args.version_id, args.dest)
    return {"downloaded_to": str(path)}


def _dispatch_resource(
    client: Client,
    resource: str,
    args: argparse.Namespace,
    output: str,
) -> int:
    """Route a resource + action to the appropriate client method."""
    action: str = args.action

    try:
        if action == "list":
            result = _handle_list(client, resource, args)

        elif action == "get":
            result = getattr(client, f"get_{resource}")(args.id)

        elif action == "create":
            extra = _kv_pairs(getattr(args, "extra", None))
            kwargs: dict[str, Any] = {
                "name": args.name,
                **extra,
            }
            if args.description:
                kwargs["description"] = args.description
            if args.owner:
                kwargs["owner"] = args.owner
            tags = _tags_list(args.tags)
            if tags is not None:
                kwargs["tags"] = tags
            if getattr(args, "license", None):
                kwargs["license"] = args.license
            result = getattr(client, f"create_{resource}")(**kwargs)

        elif action == "update":
            fields = _kv_pairs(getattr(args, "extra", None))
            if not fields:
                print("Error: --set key=value required for update", file=sys.stderr)
                return 1
            result = getattr(client, f"update_{resource}")(args.id, **fields)

        elif action == "archive":
            getattr(client, f"archive_{resource}")(
                args.id, reason=getattr(args, "reason", None)
            )
            result = {"status": "archived", "id": args.id}

        elif action == "restore":
            result = getattr(client, f"restore_{resource}")(args.id)

        elif action == "purge":
            getattr(client, f"purge_{resource}")(args.id)
            result = {"status": "purged", "id": args.id}

        elif action == "versions":
            result = _handle_versions(client, resource, args)

        elif action == "version-get":
            result = getattr(client, f"get_{resource}_version")(args.id, args.version_id)

        elif action == "version-create":
            result = _handle_version_create(client, resource, args)

        elif action == "version-delete":
            getattr(client, f"delete_{resource}_version")(args.id, args.version_id)
            result = {"status": "deleted", "id": args.version_id}

        elif action == "version-lifecycle":
            result = getattr(client, f"set_{resource}_version_lifecycle")(
                args.id, args.version_id, args.status
            )

        elif action == "content-upload":
            result = _handle_content_upload(client, resource, args)

        elif action == "content-download":
            result = _handle_content_download(client, resource, args)

        elif action == "content-verify":
            result = getattr(client, f"verify_{resource}_content")(args.id, args.version_id)

        # Module-specific
        elif action == "version-publish":
            result = client.publish_module_version(
                args.id, args.version, changelog=getattr(args, "changelog", None)
            )

        elif action == "version-upload":
            result = client.upload_module_package(args.id, args.version_id, args.file)

        elif action == "version-approve":
            result = client.approve_module_version(args.id, args.version_id)

        elif action == "version-reject":
            result = client.reject_module_version(
                args.id, args.version_id, reason=getattr(args, "reason", None)
            )

        else:
            print(f"Unknown action: {action}", file=sys.stderr)
            return 1

    except Exception as exc:  # pylint: disable=broad-except
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    render(result, fmt=output)
    return 0


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns exit code."""
    parser = argparse.ArgumentParser(
        prog="ahub",
        description=(
            "AI Asset Hub CLI. Manage models, datasets, prompts, "
            "applications, tools, artifacts, and modules."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Configuration:\n"
            "  Profile file:  ~/.ahub/config.toml\n"
            "  Environment:   AHUB_BASE_URL, AHUB_API_KEY\n\n"
            "Shell completion (after: pip install 'ai-asset-hub[completion]'):\n"
            "  bash: activate-global-python-argcomplete\n"
            "  zsh:  eval \"$(register-python-argcomplete ahub)\"\n"
        ),
    )

    # Global options
    parser.add_argument(
        "--profile", default="default", metavar="PROFILE",
        help="Config profile from ~/.ahub/config.toml (default: 'default')",
    )
    parser.add_argument(
        "--base-url", default=None, metavar="URL",
        help="API base URL (overrides profile and AHUB_BASE_URL)",
    )
    parser.add_argument(
        "--api-key", default=None, metavar="KEY",
        help="API key (overrides profile and AHUB_API_KEY)",
    )
    parser.add_argument(
        "--login", action="store_true",
        help="Prompt for email/password instead of API key",
    )
    parser.add_argument(
        "--output", "-o", default="table",
        choices=["json", "table", "yaml"],
        help="Output format (default: table)",
    )

    # Enable argcomplete if installed
    try:
        import argcomplete  # type: ignore[import-untyped]
        _has_argcomplete = True
    except ImportError:
        _has_argcomplete = False

    sub = parser.add_subparsers(dest="resource", required=True)

    # Build resource sub-parsers for the 7 types
    for _resource in ("model", "dataset", "prompt", "application", "tool", "artifact", "module"):
        _build_resource_parser(sub, _resource)

    # search (flat, not nested)
    p_search = sub.add_parser("search", help="Search across all asset types")
    p_search.add_argument("-q", "--query", dest="q", metavar="Q")
    p_search.add_argument("--type", dest="asset_type", metavar="TYPE",
                          choices=["model", "dataset", "prompt", "application", "tool", "artifact"])
    p_search.add_argument("--owner")
    p_search.add_argument("--tag")
    p_search.add_argument("--semantic", action="store_true")
    p_search.add_argument("-n", "--limit", type=int, default=20)

    if _has_argcomplete:
        argcomplete.autocomplete(parser)

    args = parser.parse_args(argv)

    # Resolve connection parameters
    base_url, api_key = resolve_client_args(
        profile=args.profile,
        base_url=getattr(args, "base_url", None),
        api_key=getattr(args, "api_key", None),
    )

    client = Client(base_url=base_url, api_key=api_key)

    if args.login and not api_key:
        email = input("Email: ")
        password = getpass.getpass("Password: ")
        try:
            client.login(email, password)
        except Exception as exc:
            print(f"Login failed: {exc}", file=sys.stderr)
            return 1

    output = args.output

    # Search is handled directly (not a resource)
    if args.resource == "search":
        try:
            results = client.search(
                q=args.q,
                asset_type=args.asset_type,
                owner=args.owner,
                tag=args.tag,
                semantic=args.semantic,
                limit=args.limit,
            )
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        render(results, fmt=output)
        return 0

    return _dispatch_resource(client, args.resource, args, output)


if __name__ == "__main__":
    sys.exit(main())
