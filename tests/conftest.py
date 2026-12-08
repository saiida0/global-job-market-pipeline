"""Keep test imports independent of developer secrets and local databases."""

import pytest


_test_environment = pytest.MonkeyPatch()
for _name, _value in {
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_DB": "test_only",
    "POSTGRES_USER": "test_only",
    "POSTGRES_PASSWORD": "test_only",
}.items():
    _test_environment.setenv(_name, _value)

_test_environment.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)


def pytest_unconfigure(config):
    """Restore the process environment after the test session."""
    _test_environment.undo()
