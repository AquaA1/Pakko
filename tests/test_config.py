import json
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


def test_load_config_partial_json_uses_defaults(tmp_path: Path) -> None:
    config_file = tmp_path / "config.json"
    config_file.write_text('{"theme": "nord"}', encoding="utf-8")

    cfg = load_config(config_file)
    assert cfg.theme == "nord"
    assert cfg.source_priority == (Source.DNF, Source.FLATPAK)
    assert cfg.cache_ttl_hours == 24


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
    with pytest.raises(ValueError):
        Config(cache_ttl_hours=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Config(source_priority=())
    with pytest.raises(ValueError):
        Config(source_priority="dnf")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Config(theme="   ")

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_config(malformed)

    bad_root = tmp_path / "bad.json"
    bad_root.write_text('["not", "an", "object"]', encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(bad_root)

    for payload in (
        '{"source_priority": "dnf"}',
        '{"source_priority": 123}',
        '{"source_priority": null}',
        '{"source_priority": []}',
        '{"source_priority": ["snap"]}',
        '{"cache_ttl_hours": true}',
        '{"cache_ttl_hours": "24"}',
        '{"cache_ttl_hours": null}',
        '{"theme": ""}',
    ):
        cfg_file = tmp_path / "invalid.json"
        cfg_file.write_text(payload, encoding="utf-8")
        with pytest.raises(ValueError):
            load_config(cfg_file)


def test_save_config_atomic_cleans_up_temp_file_on_failure(
    monkeypatch, tmp_path: Path
) -> None:
    config_file = tmp_path / "config.json"
    save_config(Config(theme="original"), config_file)

    def failing_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr("pakko.config.os.replace", failing_replace)

    with pytest.raises(OSError, match="disk full"):
        save_config(Config(theme="updated"), config_file)

    assert load_config(config_file).theme == "original"
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]
