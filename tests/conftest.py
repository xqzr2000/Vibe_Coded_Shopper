import pytest


@pytest.fixture(autouse=True)
def _offline_defaults(monkeypatch, tmp_path):
    """Tests never browse the real web or write run logs into the repo by default."""
    monkeypatch.setenv("SHOPPER_BROWSE", "0")
    monkeypatch.setenv("SHOPPER_RUNS_DIR", str(tmp_path / "runs"))
