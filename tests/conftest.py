import pytest

from src.news.models import init_db


@pytest.fixture(autouse=True)
def database_in_temp_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HTT_HOME", str(tmp_path / "tracker data"))
    for name in ("GNEWS_API_KEY", "FINNHUB_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    init_db()
