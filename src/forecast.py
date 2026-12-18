"""Quarterly forecasts shared by the publisher and the evaluation command."""

from statistics import fmean, linear_regression

import pandas as pd

TRAINING_QUARTERS = 3
TEST_QUARTERS = 4


def predict(frame: pd.DataFrame, test_quarters: int = TEST_QUARTERS) -> pd.DataFrame:
    """Refit on a validated panel, using only quarters before each target."""
    panel = frame.pivot(index="quarter_code", columns="state", values="income_real_brl").sort_index()
    if not 1 <= test_quarters <= len(panel) - TRAINING_QUARTERS:
        raise ValueError("Keep at least three training quarters and one test quarter.")

    records = []
    for target in range(len(panel) - test_quarters, len(panel)):
        history = panel.iloc[:target]
        changes = history.diff().iloc[1:]
        # Each historical training pair belongs to the same state in adjacent quarters.
        prior_changes = changes.iloc[:-1].to_numpy().ravel().tolist()
        next_changes = changes.iloc[1:].to_numpy().ravel().tolist()
        if min(prior_changes) == max(prior_changes):
            slope, intercept = 0.0, fmean(next_changes)
        else:
            slope, intercept = linear_regression(prior_changes, next_changes)
        last = history.iloc[-1]
        predicted = last + intercept + slope * changes.iloc[-1]
        for state in panel.columns:
            records.append({
                "origin": history.index[-1], "target": panel.index[target], "state": state,
                "actual_brl": panel.iloc[target][state], "last_value_brl": last[state],
                "regression_brl": predicted[state],
            })
    return pd.DataFrame.from_records(records)


def forecast_csv(results: pd.DataFrame) -> str:
    return results.to_csv(index=False, float_format="%.6f", lineterminator="\n")
