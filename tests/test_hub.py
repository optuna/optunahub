from __future__ import annotations

import os
import shutil

import optuna
import pytest
from pytest import MonkeyPatch

import optunahub
from optunahub import _conf
from optunahub.hub import _build_git_repo_url
from optunahub.hub import _extract_hostname


@pytest.mark.parametrize(
    "git_command",
    [
        pytest.param("/usr/bin/git"),
        pytest.param(None, marks=pytest.mark.github_api),
    ],
)
def test_load_module(monkeypatch: MonkeyPatch, git_command: str | None) -> None:
    def objective(trial: optuna.Trial) -> float:
        x = trial.suggest_float("x", 0, 1)

        return x

    monkeypatch.setattr(shutil, "which", lambda cmd: git_command)
    m = optunahub.load_module("samplers/simulated_annealing", force_reload=True)
    assert m.__name__ == "optunahub_registry.package.samplers.simulated_annealing"

    # Confirm no error occurs by running optimization
    sampler = m.SimulatedAnnealingSampler()
    study = optuna.create_study(sampler=sampler)
    study.optimize(objective, n_trials=10)


def test_load_local_module() -> None:
    def objective(trial: optuna.Trial) -> float:
        x = trial.suggest_float("x", 0, 1)

        return x

    m = optunahub.load_local_module(
        "package_for_test_hub",
        registry_root=os.path.dirname(__file__),
    )
    assert m.__name__ == "optunahub_registry.package.package_for_test_hub"

    # Confirm no error occurs by running optimization
    sampler = m.TestSampler()
    study = optuna.create_study(sampler=sampler)
    study.optimize(objective, n_trials=10)


@pytest.mark.parametrize(
    "uri, expected_hostname",
    [
        ("git@github.com", "github.com"),
        ("git@github.com:", "github.com"),
        ("git@github.com/org", "github.com"),
        ("git@gitlab.example.com", "gitlab.example.com"),
        ("https://api.github.com", "api.github.com"),
        ("https://gitlab.example.com/api/v4/", "gitlab.example.com"),
        ("git@", None),
        ("git@:", None),
        ("", None),
        ("https://", None),
    ],
)
def test_extract_hostname(uri: str, expected_hostname: str | None) -> None:
    assert _extract_hostname(uri) == expected_hostname


@pytest.mark.parametrize(
    "base_url, expected_url",
    [
        ("https://github.com", "https://github.com/optuna/optunahub-registry"),
        ("https://github.com/", "https://github.com/optuna/optunahub-registry"),
        ("ssh://git@github.com", "ssh://git@github.com/optuna/optunahub-registry"),
        ("git@github.com", "git@github.com:optuna/optunahub-registry"),
        ("git@github.com:", "git@github.com:optuna/optunahub-registry"),
        ("git@gitlab.example.com:/", "git@gitlab.example.com:optuna/optunahub-registry"),
    ],
)
def test_build_git_repo_url(base_url: str, expected_url: str) -> None:
    assert _build_git_repo_url(base_url, "optuna", "optunahub-registry") == expected_url


def test_cache_home_ignores_empty_env_vars(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPTUNAHUB_CACHE_HOME", "")
    monkeypatch.setenv("XDG_CACHE_HOME", "")
    monkeypatch.setenv("LOCALAPPDATA", "")
    cache_dir = _conf.cache_home()
    assert os.path.isabs(cache_dir)
    assert cache_dir.endswith("optunahub") or cache_dir.endswith(
        os.path.join("optunahub", "cache")
    )
