"""Tests for the shared test helpers."""

import pytest
from hypothesis import settings

from conftest import build_mod_tree, find_reference_root, reference_root_env_var


def test_hypothesis_profile_runs_at_least_100_examples() -> None:
    assert settings().max_examples >= 100


def test_build_mod_tree_rejects_escaping_paths(tmp_path) -> None:
    with pytest.raises(ValueError):
        build_mod_tree(tmp_path / "m", {"../evil.txt": ""})


def test_reference_root_env_var_is_named_after_the_version() -> None:
    assert reference_root_env_var("rebellion_198") == "SOASE_REFERENCE_ROOT_REBELLION_198"


def test_find_reference_root_is_none_without_the_variable(monkeypatch) -> None:
    monkeypatch.delenv(reference_root_env_var("rebellion_198"), raising=False)

    assert find_reference_root("REBELLION_198") is None


def test_find_reference_root_reads_the_variable(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(reference_root_env_var("rebellion_198"), str(tmp_path))

    assert find_reference_root("REBELLION_198") == tmp_path
