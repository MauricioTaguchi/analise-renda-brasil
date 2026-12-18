"""Release boundaries, saved editions and failures during publication."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from src import income_pipeline as pipeline
from src.forecast_backtest import backtest, write_forecast
from src.income_pipeline import PipelinePaths, load_sidra_snapshot, load_staging, run

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = PipelinePaths(ROOT)


def as_response(frame):
    """Use the saved response's metadata with the observations from a selected panel."""
    header, *observations = load_sidra_snapshot(PUBLISHED.raw)
    templates = {row["D1N"]: row for row in observations}
    return [header, *(
        dict(templates[row.state], V=str(row.income_real_brl), D3C=str(row.quarter_code),
             D3N=f"{row.quarter_number}º trimestre {row.year}")
        for row in frame.itertuples()
    )]


def test_default_cli_keeps_both_reference_panels_across_processes(tmp_path):
    for folder in ("src", "data", "dashboard/power-bi"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    old = pd.read_csv(tmp_path / "dashboard/power-bi/snapshot_q1_2026.csv")
    new = pd.read_csv(PUBLISHED.staging)
    mixed = pd.concat([old[old.quarter_code >= 202104], new[new.quarter_code > 202601]])
    command = [sys.executable, "-m", "src.income_pipeline", "--input", "input.json"]
    source = tmp_path / "input.json"
    source.write_text(json.dumps(as_response(old)), encoding="utf-8")
    result = subprocess.run(command, cwd=tmp_path, check=True, capture_output=True, text=True)
    edition = PipelinePaths(Path(result.stdout.strip()))
    assert edition.root.parent == tmp_path / "build"
    assert PipelinePaths(tmp_path).staging.read_bytes() == PUBLISHED.staging.read_bytes()
    forecasts = pd.read_csv(edition.forecast)
    actual = old.set_index(["quarter_code", "state"]).income_real_brl
    assert len(forecasts) == 108
    assert forecasts.target.max() == 202601
    assert all(row.actual_brl == actual.loc[row.target, row.state] for row in forecasts.itertuples())
    source.write_text(json.dumps(as_response(mixed)), encoding="utf-8")
    rejected = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert rejected.returncode != 0
    assert "different SIDRA releases" in rejected.stderr
    assert list(edition.root.parent.iterdir()) == [edition.root]


@pytest.mark.parametrize("problem", ["missing", "changed"])
def test_invalid_registered_reference_blocks_publication_after_a_good_run(tmp_path, monkeypatch, problem):
    reference = tmp_path / "reference.csv"
    shutil.copyfile(PUBLISHED.staging, reference)
    monkeypatch.setattr(pipeline, "RELEASES", [
        pipeline.RELEASES[0], {**pipeline.RELEASES[1], "staging_path": str(reference)},
    ])
    payload = load_sidra_snapshot(PUBLISHED.raw)
    run(tmp_path / "before", payload)
    if problem == "missing":
        reference.rename(tmp_path / "moved.csv")
    else:
        shutil.copyfile(ROOT / "dashboard/power-bi/snapshot_q1_2026.csv", reference)
    with pytest.raises(ValueError, match="SIDRA reference"):
        run(tmp_path / "after", payload)
    assert not (tmp_path / "after").exists()


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_identical_replay_is_safe_and_other_editions_require_a_new_destination(tmp_path):
    payload = load_sidra_snapshot(PUBLISHED.raw)
    paths = PipelinePaths(tmp_path / "one")
    run(paths.root, payload)
    original = snapshot(paths.root)
    index = json.loads((paths.root / "release.json").read_text(encoding="utf-8"))
    assert index["staging_sha256"] == hashlib.sha256(paths.staging.read_bytes()).hexdigest()
    assert index["sha256"] == {
        path.as_posix(): hashlib.sha256(data).hexdigest()
        for path, data in original.items() if path != Path("release.json")
    }
    assert index["forecast_quarters"] == 4
    run(paths.root, payload)
    shorter = [row for row in payload if row.get("D3C") not in {"202602", "202603"}]
    with pytest.raises(FileExistsError):
        run(paths.root, shorter)
    with pytest.raises(FileExistsError):
        run(paths.root / "nested", payload)
    previous = backtest(load_staging(paths.staging))
    write_forecast(paths.forecast, previous)
    for path in (paths.forecast, paths.staging, paths.root / "extra.csv"):
        with pytest.raises(FileExistsError):
            write_forecast(path, previous.iloc[:27])
    assert original == snapshot(paths.root)


@pytest.mark.parametrize("fault", ["manifest", "truncation", "rename"])
def test_incomplete_publication_is_never_visible(tmp_path, monkeypatch, fault):
    payload = load_sidra_snapshot(PUBLISHED.raw)
    run(tmp_path / "one", payload)
    before = snapshot(tmp_path)
    original_write, original_rename = Path.write_text, Path.rename

    def interrupted_write(path, text, **kwargs):
        if fault == "manifest" and path.name == PUBLISHED.manifest.name:
            raise OSError("simulated interruption")
        if fault == "truncation" and path.name == PUBLISHED.forecast.name:
            text = text[:-10]
        return original_write(path, text, **kwargs)

    def interrupted_rename(path, target):
        if fault == "rename" and target == tmp_path / "two":
            raise OSError("simulated rename failure")
        return original_rename(path, target)

    monkeypatch.setattr(Path, "write_text", interrupted_write)
    monkeypatch.setattr(Path, "rename", interrupted_rename)
    with pytest.raises(OSError):
        run(tmp_path / "two", payload)
    assert sorted(tmp_path.iterdir()) == [tmp_path / "one"]
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("count", [6, 7])
def test_four_forecast_quarters_need_three_earlier_quarters(tmp_path, count):
    header, *rows = load_sidra_snapshot(PUBLISHED.raw)
    keep = sorted({row["D3C"] for row in rows})[-count:]
    run(tmp_path, [header, *(row for row in rows if row["D3C"] in keep)])
    index = json.loads((tmp_path / "release.json").read_text(encoding="utf-8"))
    assert index["forecast_quarters"] == (4 if count == 7 else 0)
    assert PipelinePaths(tmp_path).forecast.is_file() == (count == 7)
