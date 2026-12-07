from pathlib import Path

from pakko.paths import get_paths


def test_get_paths_with_custom_home(tmp_path: Path) -> None:
    paths = get_paths(home=tmp_path)

    assert paths.cache_dir == tmp_path / ".cache" / "pakko"
    assert paths.data_dir == tmp_path / ".local" / "share" / "pakko"
    assert paths.config_dir == tmp_path / ".config" / "pakko"
    assert paths.db_path == tmp_path / ".local" / "share" / "pakko" / "pakko.db"
    assert paths.adopted_dir == tmp_path / ".local" / "share" / "pakko" / "adopted"
    assert paths.cache_file == tmp_path / ".cache" / "pakko" / "packages.json"
    assert paths.config_file == tmp_path / ".config" / "pakko" / "config.json"


def test_ensure_dirs_creates_directories(tmp_path: Path) -> None:
    paths = get_paths(home=tmp_path)
    paths.ensure_dirs()

    assert paths.cache_dir.is_dir()
    assert paths.data_dir.is_dir()
    assert paths.config_dir.is_dir()


def test_get_paths_uses_mocked_home(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    paths = get_paths()

    assert paths.data_dir == tmp_path / ".local" / "share" / "pakko"
