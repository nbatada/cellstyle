import pytest


@pytest.fixture(autouse=True)
def _own_folder(tmp_path, monkeypatch):
    """cs.restyle writes the colours it picks to cellstyle.json in the working directory: each test gets its own."""
    monkeypatch.chdir(tmp_path)
    import sys
    sys.modules["cellstyle.project"]._session.clear()
