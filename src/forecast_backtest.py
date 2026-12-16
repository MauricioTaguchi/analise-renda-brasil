"""Evaluate one-quarter-ahead earnings forecasts on the official SIDRA panel."""

import argparse
import math
from pathlib import Path
from statistics import fmean, linear_regression

import pandas as pd

from src.income_pipeline import SIDRA_TABLE, SIDRA_VARIABLE, validate

ROOT = Path(__file__).resolve().parents[1]


def backtest(frame: pd.DataFrame, test_quarters: int = 4) -> pd.DataFrame:
    """Refit only on realized outcomes strictly before each forecast target."""
    validate(frame)
    if not (frame["source_table"].astype(str).eq(SIDRA_TABLE).all()
            and frame["source_variable"].astype(str).eq(SIDRA_VARIABLE).all()):
        raise ValueError("Expected SIDRA table 6472, variable 5933.")
    if not frame["income_real_brl"].map(math.isfinite).all():
        raise ValueError("Earnings must be finite.")
    panel = frame.pivot(index="quarter_code", columns="state", values="income_real_brl").sort_index()
    if not 1 <= test_quarters <= len(panel) - 3:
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


def metrics(rows: pd.DataFrame, model_column: str) -> tuple[float, float]:
    error = rows[model_column] - rows["actual_brl"]
    return float(error.abs().mean()), math.sqrt((error ** 2).mean())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/staging/income_by_state_quarter.csv")
    parser.add_argument("--output", type=Path, help="Optional CSV of every held-out prediction")
    parser.add_argument("--test-quarters", type=int, default=4)
    options = parser.parse_args()
    results = backtest(pd.read_csv(options.input), options.test_quarters)
    print("Target   N    Last MAE    OLS MAE   Last RMSE   OLS RMSE   (BRL)")
    for label, rows in [*results.groupby("target"), ("All", results)]:
        last_mae, last_rmse = metrics(rows, "last_value_brl")
        ols_mae, ols_rmse = metrics(rows, "regression_brl")
        print(f"{str(label):6s} {len(rows):3d} {last_mae:11.2f} {ols_mae:10.2f}"
              f" {last_rmse:11.2f} {ols_rmse:10.2f}")
    if options.output:
        results.to_csv(options.output, index=False, float_format="%.6f", lineterminator="\n")


if __name__ == "__main__":
    main()
