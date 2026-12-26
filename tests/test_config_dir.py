"""Configuration directory placement and one-time legacy migration."""

import json
import os
import stat

import core.config as cfg


def test_default_config_dir_lives_outside_project(tmp_path, monkeypatch):
    monkeypatch.delenv("AGNES_CONFIG_DIR", raising=False)
    monkeypatch.delenv("AGNES_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    expected = os.path.join(str(tmp_path), ".agnes-video", "config")
    assert cfg._resolve_config_dir() == expected
    assert not expected.startswith(cfg._PROJECT_ROOT + os.sep)


def test_config_dir_override_and_home(tmp_path, monkeypatch):
    monkeypatch.setenv("AGNES_CONFIG_DIR", str(tmp_path / "custom"))
    monkeypatch.setenv("AGNES_HOME", str(tmp_path / "ignored-home"))
    assert cfg._resolve_config_dir() == str(tmp_path / "custom")

    monkeypatch.delenv("AGNES_CONFIG_DIR")
    assert cfg._resolve_config_dir() == str(tmp_path / "ignored-home" / "config")


def _write_legacy_config(base):
    base.mkdir(mode=0o700)
    payload = {"api_key": "old-key", "agnes_domain": "cn"}
    (base / "config.json").write_text(json.dumps(payload), encoding="utf-8")
    (base / "config.json").chmod(0o600)
    (base / "presets.json").write_text("[]", encoding="utf-8")
    (base / "key_fingerprint_salt").write_bytes(b"salt-value")
    cache = base / "gallery_cache"
    cache.mkdir()
    (cache / "thumb.jpg").write_bytes(b"image")
    (base / "config.json.bak2").write_text('{"api_key": "old-backup-key"}', encoding="utf-8")
    (base / "config.json.corrupt_backup").write_text("old broken backup", encoding="utf-8")
    (base / "debug.log").write_text("old key log", encoding="utf-8")
    (base / "draft.tmp").write_text("temporary key", encoding="utf-8")


def test_migration_moves_active_data_and_removes_key_backups(tmp_path):
    legacy = tmp_path / ".agnes_config"
    target = tmp_path / "home" / ".agnes-video" / "config"
    _write_legacy_config(legacy)

    assert cfg.migrate_legacy_config_dir(str(legacy), str(target)) is True

    assert not legacy.exists()
    assert json.loads((target / "config.json").read_text(encoding="utf-8"))["api_key"] == "old-key"
    assert (target / "presets.json").read_text(encoding="utf-8") == "[]"
    assert (target / "key_fingerprint_salt").read_bytes() == b"salt-value"
    assert (target / "gallery_cache" / "thumb.jpg").read_bytes() == b"image"
    for name in ("config.json.bak2", "config.json.corrupt_backup", "debug.log", "draft.tmp"):
        assert not (target / name).exists()
    if os.name != "nt":
        assert stat.S_IMODE(target.stat().st_mode) == 0o700
        assert stat.S_IMODE((target / "config.json").stat().st_mode) == 0o600
        assert stat.S_IMODE((target / "presets.json").stat().st_mode) == 0o600


def test_migration_accepts_empty_target_from_npm_launcher(tmp_path):
    """npm 启动器会先创建空 config 目录，迁移必须仍能落入目标。"""
    legacy = tmp_path / ".agnes_config"
    target = tmp_path / ".agnes-video" / "config"
    _write_legacy_config(legacy)
    target.mkdir(parents=True)

    assert cfg.migrate_legacy_config_dir(str(legacy), str(target)) is True
    assert not legacy.exists()
    assert (target / "config.json").is_file()
    assert not (target / "config.json.bak2").exists()


def test_migration_never_overwrites_an_existing_config(tmp_path):
    legacy = tmp_path / ".agnes_config"
    target = tmp_path / "config"
    _write_legacy_config(legacy)
    target.mkdir()
    (target / "config.json").write_text('{"api_key": "keep"}', encoding="utf-8")

    assert cfg.migrate_legacy_config_dir(str(legacy), str(target)) is False
    assert (target / "config.json").read_text(encoding="utf-8") == '{"api_key": "keep"}'
    assert legacy.exists()


def test_migration_cleans_redundant_legacy_copy(tmp_path):
    legacy = tmp_path / ".agnes_config"
    target = tmp_path / "config"
    _write_legacy_config(legacy)
    target.mkdir()
    for rel in ("config.json", "presets.json", "key_fingerprint_salt", "gallery_cache/thumb.jpg"):
        src = legacy / rel
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())

    assert cfg.migrate_legacy_config_dir(str(legacy), str(target)) is True
    assert not legacy.exists()
    assert not (target / "config.json.bak2").exists()
    assert (target / "config.json").exists()


def test_migration_skips_modified_existing_target(tmp_path):
    legacy = tmp_path / ".agnes_config"
    target = tmp_path / "config"
    _write_legacy_config(legacy)
    target.mkdir()
    (target / "config.json").write_text('{"api_key": "newer"}', encoding="utf-8")

    assert cfg.migrate_legacy_config_dir(str(legacy), str(target)) is False
    assert legacy.exists()


def test_migration_skips_target_inside_legacy_directory(tmp_path):
    legacy = tmp_path / ".agnes_config"
    _write_legacy_config(legacy)
    for target in (legacy, legacy / "nested" / "config"):
        assert not cfg.migrate_legacy_config_dir(str(legacy), str(target))
    assert (legacy / "config.json").is_file()
    assert not (legacy / "nested").exists()


def test_migration_retains_legacy_if_source_changes_during_copy(tmp_path, monkeypatch):
    legacy = tmp_path / ".agnes_config"
    target = tmp_path / "config"
    _write_legacy_config(legacy)
    copy = cfg.shutil.copy2

    def copy_then_edit(src, dst):
        copy(src, dst)
        if os.path.basename(src) == "config.json":
            (legacy / "config.json").write_text('{"updated":true}', encoding="utf-8")

    monkeypatch.setattr(cfg.shutil, "copy2", copy_then_edit)
    assert cfg.migrate_legacy_config_dir(str(legacy), str(target))
    assert (target / "config.json").is_file()
    assert json.loads((legacy / "config.json").read_text(encoding="utf-8")) == {"updated": True}
