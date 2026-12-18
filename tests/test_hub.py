from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

import optuna
import pytest
from pytest import MonkeyPatch

import optunahub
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
        ("git@gitlab.example.com", "gitlab.example.com"),
        ("https://api.github.com", "api.github.com"),
        ("https://gitlab.example.com/api/v4/", "gitlab.example.com"),
    ],
)
def test_extract_hostname(uri: str, expected_hostname: str) -> None:
    assert _extract_hostname(uri) == expected_hostname


def test_load_module_force_reload_clears_submodules(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    package = "samplers/force_reload_test"
    module_name = f"optunahub_registry.package.{package.replace('/', '.')}"
    version = 0

    def fake_download_via_git(
        base_url: str,
        repo_owner: str,
        repo_name: str,
        dir_path: str,
        ref: str,
        cache_dir_prefix: str,
    ) -> None:
        nonlocal version
        version += 1
        package_dir = Path(cache_dir_prefix) / dir_path
        shutil.rmtree(package_dir, ignore_errors=True)
        package_dir.mkdir(parents=True)
        if version == 1:
            (package_dir / "__init__.py").write_text(
                "from .values import VALUE\n", encoding="utf-8"
            )
            (package_dir / "values.py").write_text("VALUE = 1\n", encoding="utf-8")
        else:
            (package_dir / "__init__.py").write_text(
                "from .extra import EXTRA\nfrom .values import VALUE\n", encoding="utf-8"
            )
            (package_dir / "values.py").write_text("VALUE = 2\n", encoding="utf-8")
            (package_dir / "extra.py").write_text("EXTRA = 'updated'\n", encoding="utf-8")

    monkeypatch.setenv("OPTUNAHUB_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/git")
    monkeypatch.setattr(optunahub.hub, "_download_via_git", fake_download_via_git)

    try:
        first = optunahub.load_module(package)
        assert first.VALUE == 1

        cached = optunahub.load_module(package, force_reload=False)
        assert cached.VALUE == 1
        assert version == 1

        reloaded = optunahub.load_module(package, force_reload=True)
        assert reloaded.VALUE == 2
        assert reloaded.EXTRA == "updated"
        assert first.VALUE == 1
        assert version == 2
    finally:
        for name in list(sys.modules):
            if name == module_name or name.startswith(module_name + "."):
                del sys.modules[name]
