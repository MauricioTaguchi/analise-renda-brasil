# Data Dictionary

## Official staging dataset

`data/staging/income_by_state_quarter.csv`

| Column | Type | Description |
|---|---|---|
| quarter_code | string | SIDRA period code in `YYYYQQ` format |
| quarter | string | English display label, such as `Q1 2026` |
| year | integer | Reference year |
| quarter_number | integer | Quarter number from 1 to 4 |
| state_code | string | Two-digit IBGE federative-unit code |
| state | string | Official federative-unit name |
| region | string | Brazilian macro-region normalized to English |
| income_real_brl | float | Real average monthly income in Brazilian reais |
| source_table | string | SIDRA table identifier |
| source_variable | string | SIDRA variable identifier |

## Official ranking dataset

`data/analytics/latest_income_ranking.csv` adds:

| Column | Type | Description |
|---|---|---|
| income_year_ago_brl | float | Income for the same federative unit four quarters earlier |
| yoy_pct | float | Four-quarter percentage change |
| rank | integer | Descending rank in the latest quarter. Ties share a rank and the next rank follows without a gap. |

## Official trend dataset

`data/analytics/national_income_trend.csv`

| Column | Type | Description |
|---|---|---|
| quarter_code | string | SIDRA period code |
| quarter | string | English display label |
| simple_average_brl | float | Simple average across federative units |
| median_brl | float | Median across federative units |
| min_brl | float | Lowest federative-unit value |
| max_brl | float | Highest federative-unit value |

## Forecasts

Each row in [forecast_backtest.csv](../data/analytics/forecast_backtest.csv) covers one federal unit and one forecast quarter. All three monetary fields are in reais per month.

| Column | Description |
| --- | --- |
| origin | Last observed quarter used in the forecast, in YYYYQQ format |
| target | Quarter being predicted, one quarter after the origin |
| state | Federal unit name |
| actual_brl | Observed mean earnings in the target quarter |
| last_value_brl | Earnings at the forecast origin, carried forward as a benchmark |
| regression_brl | Origin value plus the change estimated by the regression |

## Synthetic data for the notebooks

`data/brazil_income_clean.csv`

These yearly examples use invented values. Their two-letter abbreviations differ from the numeric IBGE codes in the quarterly series.

| Column | Type | Description |
|---|---|---|
| year | integer | Reference year |
| state_code | string | Two-letter federative-unit abbreviation |
| region | string | Brazilian macro-region in English |
| average_income_brl | float | Estimated average monthly income |
| population | integer | Estimated population |
| minimum_wage_brl | integer | Reference minimum wage |
| income_in_minimum_wages | float | Average income divided by minimum wage |
| estimated_total_income_brl | float | Income multiplied by population in the synthetic example |
