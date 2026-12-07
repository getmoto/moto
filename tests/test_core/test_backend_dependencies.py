from collections import defaultdict
from collections.abc import Iterator
from typing import Any

import pytest

from moto import mock_aws, settings
from moto.backend_index import backend_url_patterns
from moto.backends import get_backend, list_of_moto_modules
from moto.core import DEFAULT_ACCOUNT_ID
from moto.core.base_backend import AccountSpecificBackend, BackendDict


def _all_backend_dicts() -> Iterator[tuple[str, BackendDict[Any]]]:
    names = set(list_of_moto_modules()) | {name for name, _ in backend_url_patterns}
    for name in sorted(names):
        try:
            backend_dict = get_backend(name)  # type: ignore[call-overload]
        except (ImportError, KeyError, AttributeError, ModuleNotFoundError):
            # Not a service, or an optional dependency is not installed
            continue
        if isinstance(backend_dict, BackendDict):
            yield name, backend_dict


def test_backends_do_not_retrieve_other_backends_on_init(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    A backend should not retrieve the backend of another service in its __init__.
    Use a property instead, to retrieve the other backend on the fly:

        @property
        def ec2_backend(self) -> EC2Backend:
            return ec2_backends[self.account_id][self.region_name]

    A backend is re-initialized when Moto resets, and a reference to another backend can become stale.
    Retrieving it during a reset can also create a new backend that the reset does not know about,
    which is then used by the next test.
    """
    if not settings.TEST_DECORATOR_MODE:
        pytest.skip("Backends live in a separate process in ServerMode/ProxyMode")

    in_init: list[str] = []
    dependencies: dict[str, set[str]] = defaultdict(set)
    original_getitem = AccountSpecificBackend.__getitem__

    def tracking_getitem(self: Any, region_name: str) -> Any:
        if in_init and self.service_name != in_init[-1]:
            dependencies[in_init[-1]].add(self.service_name)
        if region_name in self.keys():
            return original_getitem(self, region_name)
        in_init.append(self.service_name)
        try:
            return original_getitem(self, region_name)
        finally:
            in_init.pop()

    monkeypatch.setattr(AccountSpecificBackend, "__getitem__", tracking_getitem)

    with mock_aws():
        for _, backend_dict in _all_backend_dicts():
            account_specific_backend = backend_dict[DEFAULT_ACCOUNT_ID]
            region = (
                "us-east-1"
                if "us-east-1" in account_specific_backend.regions
                else "aws"
            )
            _ = account_specific_backend[region]

    assert dict(dependencies) == {}
