import pytest

from med_cot_faith import config


def test_missing_config_names_the_draft(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="planning/config-drafts/nope.yaml"):
        config.load_config("nope")


def test_loads_yaml(tmp_path, monkeypatch):
    (tmp_path / "x.yaml").write_text("a: 1\n")
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    assert config.load_config("x") == {"a": 1}
