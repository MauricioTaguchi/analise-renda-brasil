# Monthly earnings across Brazil’s states

For Q1 2026, the difference in monthly earnings between Distrito Federal and Maranhão was **R$ 84 larger in the December download** than in the August file used in Power BI. The DF figure rose by R$ 161 between files and the Maranhão figure by R$ 77.

| Q1 2026 figures | Distrito Federal | Maranhão | Difference |
| --- | ---: | ---: | ---: |
| [August extract used in Power BI](dashboard/power-bi/snapshot_q1_2026.csv) | R$ 6,720 | R$ 2,240 | R$ 4,480 |
| [December extract](data/staging/income_by_state_quarter.csv) | R$ 6,881 | R$ 2,317 | R$ 4,564 |

Both files describe the same quarter. The R$ 84 measures how the published numbers differ across downloads. The saved responses omit the reference period for prices. A change in that basis could affect real earnings, and these files alone cannot establish why the figures changed.

Open [August](https://mauriciotaguchi.com.br/demos/income/?edition=2026q1&quarter=202601&lang=en#df-ma-gap-title) and [December](https://mauriciotaguchi.com.br/demos/income/?quarter=202601&lang=en#df-ma-gap-title) at Q1 2026 and expand the calculation in each dashboard. The [release notes](docs/ARCHITECTURE.md#source-revisions) explain why I calculate annual changes within a single extract.

## What changed over the year?

In Q3 2026, average real monthly earnings fell by R$ 124 in Distrito Federal and R$ 19 in Maranhão compared with Q3 2025. The gap narrowed by **R$ 105**, from R$ 4,131 to R$ 4,026. Both quarters come from the December download.

[Explore the 27 federal units](https://mauriciotaguchi.com.br/demos/income/?lang=en&quarter=202603) · [Read the results](docs/EXECUTIVE_SUMMARY.md) · [Check the SQLite query](dashboard/power-bi/df_ma_income_gap.sql)

I used [Continuous PNAD, SIDRA table 6472](https://sidra.ibge.gov.br/tabela/6472), variable 5933. Each row measures usual real monthly earnings from all jobs for one federal unit in one quarter. The file contains 540 rows across 20 quarters, from Q4 2021 through Q3 2026. The dashboard gives each of the 26 states and Distrito Federal equal weight. A national estimate for workers requires the survey weights.

## Run locally

I use Python 3.12. From the repository root, create an environment and install the dependencies. On Windows PowerShell, use `.\.venv\Scripts\Activate.ps1` in place of the activation line below.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

These commands work offline after installation. They read the [saved response](data/raw/ibge_sidra_6472.json) and write to `build/replay/`, keeping the checked-in files intact.

```bash
python -m src.income_pipeline --input data/raw/ibge_sidra_6472.json --root build/replay
python -m src.forecast_backtest --input build/replay/data/staging/income_by_state_quarter.csv
python -m pytest
ruff check src tests
```

The first command writes the full edition, including the four-quarter backtest. The second prints the errors. Open `build/replay/dashboard/index.html` in a browser. The [ranking](data/analytics/latest_income_ranking.csv) and [quarterly series](data/analytics/national_income_trend.csv) are also available as CSVs. The [release tests](tests/test_published_release.py) rebuild the published files in a temporary directory and check the forecast errors.

Keep the generated `data/raw/` and `data/staging/` directories together for forecasting. The backtest checks the CSV against the saved response and its [manifest](data/staging/income_by_state_quarter.manifest.json). A standalone CSV must match one of the [two published extracts](data/releases.json).

To check only the DF and Maranhão results, run `python -m unittest discover -s tests -p "test_df_ma_comparison.py" -v`. This loads the two extracts separately into SQLite and checks both the archived and revised Q1 figures.

To fetch the latest 20 quarters from SIDRA, run `python -m src.income_pipeline`. The command prints a directory under `build/` identified by the last quarter and a digest of the edition. Earlier earnings estimates can change when IBGE updates the series.

I keep each download in its own directory so the figures, dashboard and forecasts always travel together. With `--root`, choose a new or empty directory. Repeating an identical build reuses the existing files. If the contents differ, the command stops and leaves that directory intact. The [publication checks](docs/ARCHITECTURE.md#publishing-an-edition) describe how to verify a build.

## Power BI and forecasting

The [Power BI Desktop file](dashboard/power-bi/BrazilIncome_Validado.pbix) embeds the August series ending in Q1 2026. Refreshing the report reloads those values. The [editable project and validation notes](dashboard/power-bi/README.md) include the [15 DAX checks](dashboard/power-bi/BrazilIncome_15_testes.png).

![Power BI overview for Q1 2026 with all 27 federal units selected](dashboard/power-bi/BrazilIncome_Q1_2026.png)

For the [forecast backtest](docs/FORECAST_BACKTEST.md), I compared a linear regression with the simple rule of carrying each state’s last observation forward. Across 108 predictions, the regression reduced mean absolute error from R$ 96.47 to R$ 90.43. The simpler rule did better in the final two quarters.

## Other files

The [notebooks](notebooks/), [SQL exercises](sql/), [charts](images/) and [earlier Power BI guide](dashboard/POWER_BI_GUIDE.md) use a separate **synthetic dataset**. The [data dictionary](docs/data_dictionary.md) distinguishes those files from the survey data. To run the notebooks, install `requirements-notebooks.txt`.

### Running the SQL exercise

From the repository root, use a fresh PostgreSQL session in a local practice database. Replace `income_lab` with its name.

```bash
psql -X -v ON_ERROR_STOP=on --single-transaction -d income_lab -f sql/schema.sql -f sql/load.sql -f sql/analysis.sql
```

The session loads 162 synthetic rows into a temporary table and runs five queries. Closing the session discards the sample. Running the load on its own in a fresh session fails because it targets `pg_temp.brazil_income` explicitly. An existing permanent table of the same name stays untouched.

[Maurício Taguchi](https://www.linkedin.com/in/mauriciotaguchi/) · [Portfolio](https://mauriciotaguchi.com.br/?lang=en) · [GitHub](https://github.com/MauricioTaguchi) · [CI results](https://github.com/MauricioTaguchi/analise-renda-brasil/actions/workflows/ci.yml)
