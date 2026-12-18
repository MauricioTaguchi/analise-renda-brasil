import unittest
from pathlib import Path

import pandas as pd

from src.forecast_backtest import backtest, metrics
from src.income_pipeline import PipelinePaths, load_sidra_snapshot, transform


class ForecastTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = PipelinePaths(Path(__file__).resolve().parents[1]).raw
        cls.panel = transform(load_sidra_snapshot(cls.source))

    def test_targets_have_trailing_state_baselines(self):
        results = backtest(self.panel)
        self.assertEqual(len(results), 108)
        lookup = self.panel.set_index(["quarter_code", "state"]).income_real_brl
        for row in results.itertuples():
            self.assertEqual(row.last_value_brl, lookup.loc[row.origin, row.state])
            self.assertEqual(row.actual_brl, lookup.loc[row.target, row.state])
        self.assertFalse(results.duplicated(["state", "target"]).any())

    def test_future_actuals_cannot_change_earlier_or_same_origin_forecasts(self):
        baseline = backtest(self.panel)
        changed = load_sidra_snapshot(self.source)
        cutoff = sorted(baseline.target.unique())[1]
        for row in changed[1:]:
            if row["D3C"] >= cutoff:
                row["V"] = str(int(row["V"]) + 10000)
        columns = ["target", "state", "last_value_brl", "regression_brl"]
        revised = backtest(transform(changed))
        pd.testing.assert_frame_equal(
            baseline.loc[baseline.target <= cutoff, columns],
            revised.loc[revised.target <= cutoff, columns],
        )

    def test_constant_increments_and_invalid_windows(self):
        synthetic = load_sidra_snapshot(self.source)
        quarters = sorted(self.panel.quarter_code.unique())
        for row in synthetic[1:]:
            row["V"] = str(2000 + 20 * quarters.index(row["D3C"]))
        frame = transform(synthetic)
        rows = backtest(frame)
        self.assertEqual(metrics(rows, "last_value_brl"), (20, 20))
        self.assertEqual(metrics(rows, "regression_brl"), (0, 0))
        for n in (0, len(frame.quarter_code.unique()) - 2):
            with self.assertRaises(ValueError):
                backtest(frame, n)

    def test_wrong_series_and_non_finite_inputs(self):
        for col, value in (("source_variable", "100"), ("income_real_brl", float("inf"))):
            frame = self.panel.copy()
            frame.loc[0, col] = value
            with self.assertRaises(ValueError):
                backtest(frame)
