import pytest

from moto.core.response import Response

HEADERS = {
    "ETag": '"abc"',
    "Last-Modified": "Wed, 01 Jan 2031 00:00:00 GMT",
    "Content-Type": "text/plain",
    "Content-Length": "5",
}


def test_not_modified_response_keeps_last_modified_header() -> None:
    response = Response(status=304, headers=HEADERS)
    headers = response.get_wsgi_headers({})

    assert headers["ETag"] == '"abc"'
    assert headers["Last-Modified"] == "Wed, 01 Jan 2031 00:00:00 GMT"
    # Other entity headers are still removed
    assert "Content-Type" not in headers
    assert "Content-Length" not in headers
    # The header is not duplicated
    assert len(headers.getlist("Last-Modified")) == 1


@pytest.mark.parametrize("status", [200, 412])
def test_other_responses_are_unchanged(status: int) -> None:
    response = Response("hello", status=status, headers=HEADERS)
    headers = response.get_wsgi_headers({})

    assert headers.getlist("Last-Modified") == ["Wed, 01 Jan 2031 00:00:00 GMT"]
    assert headers["Content-Type"] == "text/plain"


def test_head_response_keeps_content_length() -> None:
    response = Response(b"", status=200, headers={"Content-Length": "5"})
    head_headers = response.get_wsgi_headers({"REQUEST_METHOD": "HEAD"})
    assert head_headers.getlist("Content-Length") == ["5"]

    # Werkzeug's Content-Length, from the body, is kept for other requests
    get_headers = response.get_wsgi_headers({"REQUEST_METHOD": "GET"})
    assert get_headers.getlist("Content-Length") == ["0"]


def test_head_response_without_content_length() -> None:
    response = Response(b"", status=200, headers={"ETag": '"abc"'})
    headers = response.get_wsgi_headers({"REQUEST_METHOD": "HEAD"})
    assert headers.getlist("Content-Length") == ["0"]


@pytest.mark.parametrize("status", [204, 304])
def test_head_response_without_body_has_no_content_length(status: int) -> None:
    response = Response(b"", status=status, headers=HEADERS)
    headers = response.get_wsgi_headers({"REQUEST_METHOD": "HEAD"})
    assert "Content-Length" not in headers


def test_backend_app_uses_moto_response_class() -> None:
    from flask import Response as FlaskResponse

    from moto.moto_server.werkzeug_app import create_backend_app

    response_class = create_backend_app("s3").response_class
    assert issubclass(response_class, Response)
    # Flask's Response features (e.g. its default mimetype) are kept
    assert issubclass(response_class, FlaskResponse)
