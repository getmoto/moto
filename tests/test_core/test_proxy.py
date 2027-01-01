import os
import stat
import subprocess
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from unittest import SkipTest, mock

import boto3
import pytest
import requests

from moto import mock_aws, settings
from moto.moto_proxy.certificate_creator import CertificateCreator
from moto.moto_proxy.proxy3 import MotoRequestHandler
from tests.test_core.utilities import SimpleServer

url = "http://motoapi.amazonaws.com/moto-api/proxy/passthrough"


class WebRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b"real response")


@pytest.fixture
def server() -> Any:  # type: ignore[misc]
    server = SimpleServer(WebRequestHandler)
    server.start()
    yield server
    server.stop()


def test_real_request_errors() -> None:
    if not settings.is_test_proxy_mode():
        raise SkipTest("Can only be tested in ProxyMode")

    http_proxy = settings.test_proxy_mode_endpoint()
    https_proxy = settings.test_proxy_mode_endpoint()
    proxies = {"http": http_proxy, "https": https_proxy}

    # Delete all to ensure we're starting with a clean slate
    requests.delete(url, proxies=proxies)

    resp = requests.get("http://httpbin.org/robots.txt", proxies=proxies)
    assert resp.status_code == 404
    assert resp.content == b"AWS Service not recognized or supported"


def test_configure_passedthrough_urls() -> None:
    if not settings.is_test_proxy_mode():
        raise SkipTest("Can only be tested in ProxyMode")

    http_proxy = settings.test_proxy_mode_endpoint()
    https_proxy = settings.test_proxy_mode_endpoint()
    proxies = {"http": http_proxy, "https": https_proxy}

    # Delete all to ensure we're starting with a clean slate
    requests.delete(url, proxies=proxies)

    target1 = "http://httpbin.org/robots.txt"
    target2 = "http://othersite.org/"
    target3 = "https://othersite.org/"
    resp = requests.post(url, json={"http_urls": [target1]}, proxies=proxies)
    assert resp.status_code == 201
    assert resp.json() == {"http_urls": [target1], "https_hosts": []}

    # We can configure multiple URL's
    resp = requests.post(url, json={"http_urls": [target2]}, proxies=proxies)
    assert target1 in resp.json()["http_urls"]
    assert target2 in resp.json()["http_urls"]

    # Duplicate URL's are ignored
    requests.post(url, json={"http_urls": [target1]}, proxies=proxies)

    # We can retrieve the data
    resp = requests.get(url, proxies=proxies)
    assert target1 in resp.json()["http_urls"]
    assert target2 in resp.json()["http_urls"]
    assert resp.json()["https_hosts"] == []

    # Set HTTPS HOST for good measure
    resp = requests.post(url, json={"https_hosts": [target3]}, proxies=proxies)
    assert target1 in resp.json()["http_urls"]
    assert target2 in resp.json()["http_urls"]
    assert resp.json()["https_hosts"] == [target3]

    # We can delete all URL's in one go
    requests.delete(url, proxies=proxies)

    resp = requests.get(url, proxies=proxies)
    assert resp.json() == {"http_urls": [], "https_hosts": []}


def test_http_get_request_can_be_passed_through(server: Any) -> None:
    if not settings.is_test_proxy_mode():
        raise SkipTest("Can only be tested in ProxyMode")

    http_proxy = settings.test_proxy_mode_endpoint()
    https_proxy = settings.test_proxy_mode_endpoint()
    proxies = {"http": http_proxy, "https": https_proxy}

    # Delete all to ensure we're starting with a clean slate
    requests.delete(url, proxies=proxies)

    # Configure our URL as the one to passthrough
    server_url, port = server.get_host_and_port()
    target_url = f"http://127.0.0.1:{port}/robots.txt"
    requests.post(url, json={"http_urls": [target_url]}, proxies=proxies)

    resp = requests.get(target_url, proxies=proxies)
    assert resp.status_code == 200
    assert resp.content == b"real response"


def test_https_request_can_be_passed_through() -> None:
    raise SkipTest("Times out regularly")
    if not settings.is_test_proxy_mode():
        raise SkipTest("Can only be tested in ProxyMode")

    http_proxy = settings.test_proxy_mode_endpoint()
    https_proxy = settings.test_proxy_mode_endpoint()
    proxies = {"http": http_proxy, "https": https_proxy}

    # Delete all to ensure we're starting with a clean slate
    requests.delete(url, proxies=proxies)

    # Configure our URL as the one to passthrough
    target_url = "https://httpbin.org/ip"
    requests.post(url, json={"https_hosts": ["httpbin.org"]}, proxies=proxies)

    resp = requests.get(target_url, proxies=proxies)
    assert resp.status_code == 200
    assert "origin" in resp.json()


def test_parse_request_unknown_host() -> None:
    handler = MotoRequestHandler(port=5005)
    status, _, body = handler.parse_request(
        method="GET",
        host="http://httpbin.org",
        path="/robots.txt",
        headers={},
        body=b"",
    )
    assert status == 404
    assert body == b"AWS Service not recognized or supported"


@mock_aws
def test_parse_request_query_protocol() -> None:
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Inspects in-process backend state")
    handler = MotoRequestHandler(port=5005)
    status, _, _ = handler.parse_request(
        method="POST",
        host="https://sqs.us-east-1.amazonaws.com",
        path="/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=b"Action=CreateQueue&QueueName=q1&Version=2012-11-05",
    )
    assert status == 200
    urls = boto3.client("sqs", "us-east-1").list_queues()["QueueUrls"]
    assert urls[0].endswith("/q1")


@mock_aws
def test_parse_request_rest_s3_encoded_key() -> None:
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Inspects in-process backend state")
    boto3.client("s3", "us-east-1").create_bucket(Bucket="mybucket")
    handler = MotoRequestHandler(port=5005)
    status, _, _ = handler.parse_request(
        method="PUT",
        host="https://mybucket.s3.amazonaws.com",
        path="/my%2Fkey?x-id=PutObject",
        headers={"Content-Length": "5"},
        body=b"hello",
    )
    assert status == 200
    objs = boto3.client("s3", "us-east-1").list_objects_v2(Bucket="mybucket")
    assert [o["Key"] for o in objs["Contents"]] == ["my/key"]


def test_certificate_creator_generates_unique_scoped_ca_on_first_use(
    tmp_path: Path,
) -> None:
    dir_a = tmp_path / "proxy_a"
    dir_b = tmp_path / "proxy_b"

    creator_a = CertificateCreator(base_dir=str(dir_a))
    creator_b = CertificateCreator(base_dir=str(dir_b))

    creator_a.validate()
    creator_b.validate()

    for creator in (creator_a, creator_b):
        assert os.path.isfile(creator.cakey)
        assert os.path.isfile(creator.cacert)
        assert os.path.isfile(creator.certkey)
        assert os.path.isdir(creator.certdir)
        if os.name == "posix":
            assert stat.S_IMODE(os.stat(creator.cakey).st_mode) == 0o600
            assert stat.S_IMODE(os.stat(creator.certkey).st_mode) == 0o600

    # Each installation gets its own unique CA key and certificate
    ca_bytes_a = creator_a.get_ca_cert_bytes()
    ca_bytes_b = creator_b.get_ca_cert_bytes()
    assert ca_bytes_a.startswith(b"-----BEGIN CERTIFICATE-----")
    assert ca_bytes_a != ca_bytes_b
    assert Path(creator_a.cakey).read_bytes() != Path(creator_b.cakey).read_bytes()

    # Re-validating reuses the existing CA instead of rotating unexpectedly
    creator_a.validate()
    assert creator_a.get_ca_cert_bytes() == ca_bytes_a

    # Generated CA must be pathlen:0 constrained
    cert_text = subprocess.check_output(
        ["openssl", "x509", "-in", creator_a.cacert, "-noout", "-text"],
        text=True,
    )
    assert "CA:TRUE, pathlen:0" in cert_text


def test_certificate_creator_leaf_cert_verifies_against_generated_ca(
    tmp_path: Path,
) -> None:
    creator = CertificateCreator(base_dir=str(tmp_path / "proxy"))
    leaf_cert = creator.create("testbucket.s3.amazonaws.com:443")
    assert os.path.isfile(leaf_cert)

    verify = subprocess.run(
        ["openssl", "verify", "-CAfile", creator.cacert, leaf_cert],
        check=False,
        capture_output=True,
        text=True,
    )
    assert verify.returncode == 0, verify.stderr


def test_certificate_creator_propagates_openssl_failure(
    tmp_path: Path,
) -> None:
    creator = CertificateCreator(base_dir=str(tmp_path / "proxy_err"))
    with (
        mock.patch(
            "moto.moto_proxy.certificate_creator.subprocess.run",
            side_effect=subprocess.CalledProcessError(1, ["openssl"]),
        ),
        pytest.raises(subprocess.CalledProcessError),
    ):
        creator.validate()

    # Partial artifacts must not remain on failed generation
    assert not os.path.exists(creator.cakey)
    assert not os.path.exists(creator.cacert)
