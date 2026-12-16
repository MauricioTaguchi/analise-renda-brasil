# One-quarter-ahead earnings by state

**Can a research team improve its first estimate of next quarter's real monthly earnings for each Brazilian state?** Over four historical test quarters, a pooled linear regression missed by **R$ 90.43 on average**, compared with **R$ 96.47** for carrying forward each state's last reported value. This was a **6.3% reduction in mean absolute error** on this holdout. The simpler rule did better in the final two quarters.

## What is being forecast?

The target is the state-level mean of usual real monthly earnings from all jobs, as measured by [IBGE Continuous PNAD, SIDRA table 6472, variable 5933](https://sidra.ibge.gov.br/tabela/6472). One row represents one federative unit (including Distrito Federal) in one calendar quarter. The [staging CSV](../data/staging/income_by_state_quarter.csv) has 540 observations: all 27 units for 20 consecutive quarters from Q4 2021 to Q3 2026. The unit of error is reais per month.

The initial training window contains Q4 2021 through Q3 2025. The final four quarters are a rolling one-step holdout: for each target quarter, refit using only earlier realized quarters, then predict all 27 units before scoring them. Once that quarter is observed it enters the training history for the next origin. This produces 108 predictions. There is no random row split or hyperparameter search.

## Two forecasting rules

- **Last value:** carry forward the most recent available earnings for that state.
- **Linear regression:** from the training history, calculate quarter-to-quarter changes separately for each state. Fit the next change to an intercept and the most recent change using ordinary least squares, pooling states and weighting each state-quarter equally. Add that estimated change to the state's last observed level. The first training window provides 14 pairs of changes per state (378 pairs).

Both rules use the previous earnings release. Neither uses predictors from the target quarter. The test explicitly changes future observations and checks that prior forecasts, including forecasts for the first changed quarter, stay the same.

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

For an analyst preparing a provisional regional brief, this model can supply a first estimate with a historical error benchmark. Large local movements still need review against the next survey release. Four test quarters span only one annual cycle. The states share economic shocks, so 108 predictions do not represent 108 independent experiments. This is a retrospective backtest on one published snapshot. It assumes the previous quarter's release was available at the forecast origin and cannot recreate revisions or price-base changes between historical vintages. It provides point estimates, not prediction intervals, national population-weighted estimates or causal explanations.

## Reproduce offline

With the [repository dependencies](../requirements.txt) installed, run these commands from its root:

```bash
python -m src.forecast_backtest --output data/analytics/forecast_backtest.csv
python -m pytest
```

The command prints both metrics by quarter and overall. The CSV stores forecasts to six decimal places. Scores are computed before display rounding. The staging CSV has SHA-256 `c9baf773e765d962af1f2217f6ef32c5814eaf6d57039dcf89a10c39374c4f9f` (UTF-8, LF). The [raw SIDRA response](../data/raw/ibge_sidra_6472.json), [forecast code](../src/forecast_backtest.py) and [regression tests](../tests/test_forecast_backtest.py) are included.
