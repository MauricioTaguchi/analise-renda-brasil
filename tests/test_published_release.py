"""Cross-check every published output against its own source release."""

import tempfile
from pathlib import Path

import pandas as pd

from src.forecast_backtest import backtest, metrics
from src.income_pipeline import PipelinePaths, load_sidra_snapshot, run

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = PipelinePaths(ROOT)


def test_offline_rebuild_matches_published_artifacts():
    payload = load_sidra_snapshot(PUBLISHED.raw)
    with tempfile.TemporaryDirectory() as directory:
        rebuilt = PipelinePaths(Path(directory))
        run(rebuilt.root, payload)
        for artifact in (
            rebuilt.raw, rebuilt.staging, rebuilt.manifest, rebuilt.ranking,
            rebuilt.trend, rebuilt.dashboard, rebuilt.summary, rebuilt.forecast,
        ):
            published = ROOT / artifact.relative_to(rebuilt.root)
            assert artifact.read_text(encoding="utf-8") == published.read_text(encoding="utf-8"), artifact.name


def test_source_revisions_use_two_complete_windows():
    current = pd.read_csv(PUBLISHED.staging)
    archive = pd.read_csv(ROOT / "dashboard/power-bi/snapshot_q1_2026.csv")
    assert len(archive) == len(current) == 540
    assert (current.quarter_code.min(), current.quarter_code.max()) == (202104, 202603)
    assert (archive.quarter_code.min(), archive.quarter_code.max()) == (202102, 202601)
    shared = current.merge(archive, on=["quarter_code", "state_code"], validate="one_to_one")
    assert len(shared) == 486
    assert (shared.income_real_brl_x != shared.income_real_brl_y).all()


def test_published_predictions_and_error_metrics():
    results = backtest(pd.read_csv(PUBLISHED.staging))
    saved = pd.read_csv(ROOT / "data/analytics/forecast_backtest.csv")
    pd.testing.assert_frame_equal(results, saved, rtol=0, atol=0.00000051)
    assert results.groupby("target").size().to_dict() == {202504: 27, 202601: 27, 202602: 27, 202603: 27}
    baseline, baseline_rmse = metrics(results, "last_value_brl")
    regression, regression_rmse = metrics(results, "regression_brl")
    assert (round(baseline, 2), round(baseline_rmse, 2)) == (96.47, 135.05)
    assert (round(regression, 2), round(regression_rmse, 2)) == (90.43, 128.94)
    assert round((1 - regression / baseline) * 100, 1) == 6.3
    errors = (results.regression_brl - results.actual_brl).abs()
    assert (errors < (results.last_value_brl - results.actual_brl).abs()).sum() == 59
    assert round(errors.max(), 2) == 603.24
