"""Unit tests for the dataminer CLI."""

import json

import httpx
import pytest
import respx

from src.cli import build_parser, main

# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def test_parser_full_sync() -> None:
    parser = build_parser()
    args = parser.parse_args(["full-sync"])
    assert args.command == "full-sync"


def test_parser_sync_entity() -> None:
    parser = build_parser()
    args = parser.parse_args(["sync", "ships"])
    assert args.command == "sync"
    assert args.entity == "ships"
    assert args.source is None


def test_parser_sync_entity_with_source() -> None:
    parser = build_parser()
    args = parser.parse_args(["sync", "locations", "--source", "uex"])
    assert args.command == "sync"
    assert args.entity == "locations"
    assert args.source == "uex"


def test_parser_list_sources() -> None:
    parser = build_parser()
    args = parser.parse_args(["list-sources"])
    assert args.command == "list-sources"


def test_parser_custom_base_url_and_token() -> None:
    parser = build_parser()
    args = parser.parse_args(["--base-url", "http://custom:9999", "--token", "my-jwt", "full-sync"])
    assert args.base_url == "http://custom:9999"
    assert args.token == "my-jwt"
    assert args.command == "full-sync"


def test_parser_requires_command() -> None:
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args([])


# ---------------------------------------------------------------------------
# Command execution (with respx mocking)
# ---------------------------------------------------------------------------


@respx.mock
def test_list_sources_command(capsys) -> None:
    respx.get("http://localhost:8008/sources").mock(
        return_value=httpx.Response(200, json={"sources": [{"name": "uex", "available": True}]})
    )

    main(["list-sources"])

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["sources"][0]["name"] == "uex"


@respx.mock
def test_full_sync_command(capsys) -> None:
    respx.post("http://localhost:8008/sync").mock(
        return_value=httpx.Response(200, json={"results": [{"entity": "ships", "count": 5}]})
    )

    main(["--token", "test-jwt", "full-sync"])

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["results"][0]["count"] == 5


@respx.mock
def test_sync_entity_command(capsys) -> None:
    respx.post("http://localhost:8008/sync/ships").mock(
        return_value=httpx.Response(200, json={"entity": "ships", "count": 42})
    )

    main(["--token", "test-jwt", "sync", "ships"])

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["count"] == 42


@respx.mock
def test_sync_entity_with_source_command(capsys) -> None:
    respx.post("http://localhost:8008/sync/ships/uex").mock(
        return_value=httpx.Response(200, json={"entity": "ships", "count": 10})
    )

    main(["--token", "test-jwt", "sync", "ships", "--source", "uex"])

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["count"] == 10


@respx.mock
def test_http_error_exits_with_code_1() -> None:
    respx.post("http://localhost:8008/sync").mock(return_value=httpx.Response(401, text="Unauthorized"))

    with pytest.raises(SystemExit) as exc_info:
        main(["--token", "bad", "full-sync"])

    assert exc_info.value.code == 1


def test_connect_error_exits_with_code_1() -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--base-url", "http://localhost:1", "list-sources"])

    assert exc_info.value.code == 1
