from pathlib import Path

import pytest

from pakko.config import Config, load_config, save_config
from pakko.models import Source


def test_config_defaults() -> None:
    cfg = Config()
    assert cfg.source_priority == (Source.DNF, Source.FLATPAK)
    assert cfg.cache_ttl_hours == 24
    assert cfg.theme == "default"


def test_load_config_missing_file_returns_defaults(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "missing.json")
    assert cfg == Config()


def test_save_and_load_config_roundtrip(tmp_path: Path) -> None:
    config_file = tmp_path / "config" / "config.json"
    custom = Config(
        source_priority=(Source.FLATPAK, Source.DNF),
        cache_ttl_hours=12,
        theme="btop-dark",
    )

    written = save_config(custom, config_file)
    assert written == config_file
    loaded = load_config(config_file)
    assert loaded == custom


def test_invalid_config_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Config(cache_ttl_hours=-1)

    bad_file = tmp_path / "bad.json"
    bad_file.write_text('["not", "an", "object"]', encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(bad_file)
