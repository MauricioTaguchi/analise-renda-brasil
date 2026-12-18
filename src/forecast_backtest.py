"""Evaluate one-quarter-ahead earnings forecasts on the official SIDRA panel."""

import argparse
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from src.forecast import TEST_QUARTERS, forecast_csv, predict
from src.income_pipeline import load_staging, validate

ROOT = Path(__file__).resolve().parents[1]


def backtest(frame: pd.DataFrame, test_quarters: int = TEST_QUARTERS) -> pd.DataFrame:
    """Refit only on realized outcomes strictly before each forecast target."""
    validate(frame)
    return predict(frame, test_quarters)


def metrics(rows: pd.DataFrame, model_column: str) -> tuple[float, float]:
    error = rows[model_column] - rows["actual_brl"]
    return float(error.abs().mean()), math.sqrt((error ** 2).mean())


def write_forecast(path: Path, results: pd.DataFrame) -> None:
    """Create an export without replacing the input, a release or another experiment."""
    content = forecast_csv(results)
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return
    if path.exists() or any((p / "release.json").is_file() for p in path.resolve().parents):
        raise FileExistsError(f"Choose a new output file outside the published edition: {path}")
    with TemporaryDirectory(dir=path.parent) as directory:
        pending = Path(directory) / "forecast.csv"
        pending.write_text(content, encoding="utf-8", newline="\n")
        path.hardlink_to(pending)  # Fails if another process published the path first.


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/staging/income_by_state_quarter.csv")
    parser.add_argument("--output", type=Path, help="Optional CSV of every held-out prediction")
    parser.add_argument("--test-quarters", type=int, default=TEST_QUARTERS)
    options = parser.parse_args()
    results = backtest(load_staging(options.input), options.test_quarters)
    print("Target   N    Last MAE    OLS MAE   Last RMSE   OLS RMSE   (BRL)")
    for label, rows in [*results.groupby("target"), ("All", results)]:
        last_mae, last_rmse = metrics(rows, "last_value_brl")
        ols_mae, ols_rmse = metrics(rows, "regression_brl")
        print(f"{str(label):6s} {len(rows):3d} {last_mae:11.2f} {ols_mae:10.2f}"
              f" {last_rmse:11.2f} {ols_rmse:10.2f}")
    if options.output:
        write_forecast(options.output, results)


if __name__ == "__main__":
    main()
