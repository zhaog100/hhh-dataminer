"""Dataminer CLI — thin wrapper that calls the FastAPI endpoints via HTTP."""

from __future__ import annotations

import argparse
import json
import sys

import httpx

_DEFAULT_BASE = "http://localhost:8008"


def _base_url(args: argparse.Namespace) -> str:
    return args.base_url.rstrip("/")


def _headers(args: argparse.Namespace) -> dict[str, str]:
    if args.token:
        return {"Authorization": f"Bearer {args.token}"}
    return {}


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2))


# ------------------------------------------------------------------
# Commands
# ------------------------------------------------------------------


def _full_sync(args: argparse.Namespace) -> None:
    response = httpx.post(f"{_base_url(args)}/sync", headers=_headers(args), timeout=300)
    response.raise_for_status()
    _print_json(response.json())


def _sync_entity(args: argparse.Namespace) -> None:
    url = f"{_base_url(args)}/sync/{args.entity}"
    if args.source:
        url = f"{url}/{args.source}"
    response = httpx.post(url, headers=_headers(args), timeout=300)
    response.raise_for_status()
    _print_json(response.json())


def _list_sources(args: argparse.Namespace) -> None:
    response = httpx.get(f"{_base_url(args)}/sources", timeout=10)
    response.raise_for_status()
    _print_json(response.json())


# ------------------------------------------------------------------
# Parser
# ------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dataminer", description="H³ Dataminer CLI")
    parser.add_argument("--base-url", default=_DEFAULT_BASE, help="Dataminer API base URL")
    parser.add_argument("--token", default=None, help="JWT bearer token for authentication")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("full-sync", help="Full sync of all entities from all sources")

    sync_parser = sub.add_parser("sync", help="Sync a single entity type")
    sync_parser.add_argument("entity", help="Entity type (locations, distances, ships, commodities, contracts)")
    sync_parser.add_argument("--source", default=None, help="Sync from a specific source only")

    sub.add_parser("list-sources", help="List configured data sources")

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        match args.command:
            case "full-sync":
                _full_sync(args)
            case "sync":
                _sync_entity(args)
            case "list-sources":
                _list_sources(args)
    except httpx.HTTPStatusError as exc:
        print(f"Error: {exc.response.status_code} — {exc.response.text}", file=sys.stderr)
        sys.exit(1)
    except httpx.ConnectError:
        print(f"Error: cannot connect to {_base_url(args)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
