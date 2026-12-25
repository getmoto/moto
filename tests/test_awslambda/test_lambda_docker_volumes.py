import io
import os
import zipfile
from unittest.mock import MagicMock

import pytest

from moto.awslambda.models import (
    _DockerDataVolumeContext,
    _DockerDataVolumeLayerContext,
)


def _zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("lambda_function.py", "def lambda_handler(event, context): pass")
    return buf.getvalue()


def _fake_docker_client() -> MagicMock:
    client = MagicMock()
    client.volumes.list.return_value = []
    client.volumes.create.side_effect = lambda name: MagicMock(name=name)
    return client


def _fake_function(code_digest: str) -> MagicMock:
    fn = MagicMock()
    fn.code_digest = code_digest
    fn.code_bytes = _zip()
    fn.layers = [{"Arn": "arn:aws:lambda:us-east-1:123456789012:layer:my-layer:1"}]
    fn.docker_client = _fake_docker_client()
    return fn


def test_code_volume_is_per_process_and_removed_by_last_user():
    # Another process (e.g. a pytest-xdist worker) running the same code must not share the
    # volume: it would remove it while this process still uses it
    fn = _fake_function("digest-volume-test")
    with _DockerDataVolumeContext(fn) as outer:
        with _DockerDataVolumeContext(fn) as inner:
            assert inner._vol_ref is outer._vol_ref
        fn.docker_client.volumes.create.assert_called_once_with(
            f"digest-volume-test-{os.getpid()}"
        )
        outer._vol_ref.volume.remove.assert_not_called()
    outer._vol_ref.volume.remove.assert_called_once()


def test_layer_volume_is_per_process_and_removed_by_last_user(
    monkeypatch: pytest.MonkeyPatch,
):
    backends = MagicMock()
    backends.__getitem__.return_value.__getitem__.return_value.layers_versions_by_arn.return_value.code_bytes = _zip()
    monkeypatch.setattr("moto.awslambda.models.lambda_backends", backends)
    fn = _fake_function("digest-layer-volume-test")
    ctx = _DockerDataVolumeLayerContext(fn)
    with ctx:
        fn.docker_client.volumes.create.assert_called_once_with(
            f"{ctx.hash}-{os.getpid()}"
        )
    ctx._vol_ref.volume.remove.assert_called_once()
