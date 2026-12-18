"""Guard the complete panel, including when every individual key looks valid."""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from src.forecast_backtest import backtest, main
from src.income_pipeline import (
    PipelinePaths,
    build_analytics,
    load_sidra_snapshot,
    load_staging,
    run,
    staging_sha256,
    transform,
    validate,
)

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = PipelinePaths(ROOT)
ARCHIVE = ROOT / "dashboard/power-bi/snapshot_q1_2026.csv"


def mixed_panel():
    old = pd.read_csv(ARCHIVE)
    new = pd.read_csv(PUBLISHED.staging)
    return pd.concat([old[old.quarter_code >= 202104], new[new.quarter_code > 202601]], ignore_index=True)


def test_complete_but_mixed_csv_fails_validation_and_backtest():
    mixed = mixed_panel()
    assert mixed.groupby("quarter_code").size().tolist() == [27] * 20
    for operation in (validate, build_analytics, backtest):
        with pytest.raises(ValueError, match="single source"):
            operation(mixed)


def test_mixed_saved_response_is_rejected_before_writing(tmp_path):
    mixed = mixed_panel().set_index(["quarter_code", "state_code"])
    payload = load_sidra_snapshot(PUBLISHED.raw)
    for row in payload[1:]:
        key = int(row["D3C"]), int(row["D1C"])
        row["V"] = str(mixed.at[key, "income_real_brl"])
    with pytest.raises(ValueError, match="different SIDRA releases"):
        run(tmp_path, payload)
    assert not list(tmp_path.iterdir())


def test_single_edit_in_transformed_response_invalidates_source():
    frame = transform(load_sidra_snapshot(PUBLISHED.raw))
    frame.loc[0, "income_real_brl"] += 1
    with pytest.raises(ValueError, match="single source"):
        backtest(frame)


@pytest.mark.parametrize("source", [ARCHIVE, PUBLISHED.staging])
def test_both_published_snapshots_work_individually(source):
    frame = load_staging(source)
    assert len(backtest(frame.sample(frac=1, random_state=21))) == 108


def test_forecast_cli_does_not_overwrite_prior_results_on_integrity_error(tmp_path, monkeypatch):
    paths = PipelinePaths(tmp_path / "edition")
    run(paths.root, load_sidra_snapshot(PUBLISHED.raw))
    output = tmp_path / "forecasts.csv"
    monkeypatch.setattr(sys, "argv", ["backtest", "--input", str(paths.staging), "--output", str(output)])
    main()
    original = output.read_bytes()
    mixed = mixed_panel()
    mixed.to_csv(paths.staging, index=False)
    with pytest.raises(ValueError, match="single source"):
        main()
    # Recomputing just the CSV checksum cannot conceal the mismatch with the raw data.
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    manifest["staging_sha256"] = staging_sha256(mixed)
    paths.manifest.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="source observations"):
        main()
    assert output.read_bytes() == original


def test_changed_raw_source_rejected_before_forecasting(tmp_path):
    paths = PipelinePaths(tmp_path)
    payload = load_sidra_snapshot(PUBLISHED.raw)
    run(tmp_path, payload)
    payload[1]["V"] = "1"
    paths.raw.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="response differs"):
        load_staging(paths.staging)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("unit_code", "2"), ("observations", 513), ("last_quarter", "202602"),
        ("price_reference_period", "202601"), ("retrieved_on", "2026-08-15"), ("source_url", None),
    ],
)
def test_manifest_must_describe_the_saved_observations(tmp_path, field, value):
    paths = PipelinePaths(tmp_path)
    run(tmp_path, load_sidra_snapshot(PUBLISHED.raw))
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    manifest[field] = value
    paths.manifest.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="source observations"):
        load_staging(paths.staging)


def test_new_complete_release_can_be_forecast_with_its_manifest(tmp_path):
    payload = load_sidra_snapshot(PUBLISHED.raw)
    for row in payload[1:]:
        row["V"] = str(int(row["V"]) + 100)
    paths = PipelinePaths(tmp_path)
    run(tmp_path, payload)
    frame = load_staging(paths.staging)
    assert len(backtest(frame)) == 108
    # Without its source metadata, an unregistered standalone panel is unverifiable.
    with pytest.raises(ValueError, match="single source"):
        backtest(pd.read_csv(paths.staging))


def test_live_manifest_records_the_actual_request_time_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr("src.income_pipeline.fetch_sidra", lambda: load_sidra_snapshot(PUBLISHED.raw))
    paths = PipelinePaths(tmp_path)
    run(tmp_path)
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    assert manifest["retrieved_at_utc"][:10] == manifest["retrieved_on"]
    assert len(load_staging(paths.staging)) == 540
