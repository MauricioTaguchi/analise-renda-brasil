# One-quarter-ahead earnings by state

I wanted to know whether the last change in earnings helped predict the next one. Across four quarters, a linear regression reduced mean absolute error by **6.3%**, from R$ 96.47 to R$ 90.43. Simply repeating the last value worked better in the final two quarters.

## What is being forecast?

I used the average real monthly earnings people usually receive from all jobs, as measured by [IBGE Continuous PNAD, SIDRA table 6472, variable 5933](https://sidra.ibge.gov.br/tabela/6472). The [staging CSV](../data/staging/income_by_state_quarter.csv) contains 540 observations across all 27 federal units, including Distrito Federal. It covers Q4 2021 through Q3 2026.

I trained the first model through Q3 2025 and forecast Q4 2025 for each federal unit. For each subsequent quarter, I added the previous quarter’s observations to the training data and fitted the model again. Four rounds produced 108 predictions.

## Two forecasting rules

- **Last value.** Carry forward each state’s most recent earnings estimate.
- **Linear regression.** For each state, pair each quarter’s change with the following quarter’s change. Fit a single line to those pairs across all states, weighting each pair equally. Add the predicted change to the state’s last observed level. The first model used 14 pairs per state, or 378 pairs in total.

Both rules use a single December 2026 download. The [integrity tests](../tests/test_release_integrity.py) check that the backtest refuses a mixture of the two releases, even when it contains 27 observations in every quarter. The [test for future observations](../tests/test_forecast_backtest.py) changes the values from a given quarter onward in a separate input and checks that all predictions up to and including that quarter stay the same.

## Results by target quarter

| Target | Predictions | Last value MAE | Regression MAE | Last value RMSE | Regression RMSE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q4 2025 | 27 | 98.04 | 72.21 | 120.64 | 95.84 |
| Q1 2026 | 27 | 90.70 | 69.62 | 124.95 | 103.08 |
| Q2 2026 | 27 | 116.30 | 130.86 | 182.00 | 182.71 |
| Q3 2026 | 27 | 80.85 | 89.04 | 98.29 | 115.36 |
| **All (R$)** | **108** | **96.47** | **90.43** | **135.05** | **128.94** |

MAE is the mean of absolute prediction errors. RMSE is the square root of the mean squared error and gives larger misses more weight. Both pooled figures use all 108 observations. Each state counts once per quarter, irrespective of population. [Inspect each forecast and its observed value](../data/analytics/forecast_backtest.csv).

## Where it breaks down

In Distrito Federal, the survey estimate fell from R$ 6,881 in Q1 2026 to R$ 6,225 in Q2 2026. The regression forecast R$ 6,828.24, an error of R$ 603.24. The last-value rule missed by R$ 656. In Amapá, the regression's four-quarter MAE was R$ 215.26, above the last-value rule's R$ 173.00. The regression came closer on 59 of 108 individual predictions.

I’d keep the last-value rule as a benchmark. Four test quarters cover just one annual cycle, and shared economic shocks can move several states at once. The 108 errors are related. Using one download also means this test cannot reconstruct the exact figures available to a forecaster before each revision.

## Reproduce offline

After [installing the dependencies](../README.md#run-locally), run these commands from the repository root.

```bash
python -m src.forecast_backtest
python -m pytest
```

The command prints both metrics by quarter and overall. The [published CSV](../data/analytics/forecast_backtest.csv) stores forecasts to six decimal places. Scores are computed before display rounding. The staging CSV has SHA-256 `c9baf773e765d962af1f2217f6ef32c5814eaf6d57039dcf89a10c39374c4f9f` (UTF-8, LF). The [raw SIDRA response](../data/raw/ibge_sidra_6472.json), [forecast code](../src/forecast_backtest.py) and [regression tests](../tests/test_forecast_backtest.py) are included.
