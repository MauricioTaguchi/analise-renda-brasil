# Executive Summary · Real monthly earnings in Q3 2026

IBGE reported the highest average in **Distrito Federal** (R$ 6,306.00)
and the lowest in **Maranhão** (R$ 2,280.00).
The highest annual rate of change was **14.78%** in **Ceará**.

## How did the earnings gap between DF and Maranhão change?

The gap in real monthly earnings between Distrito Federal and Maranhão decreased by R$ 105.00.

| Quarter | Distrito Federal | Maranhão | DF minus MA | DF / MA |
| --- | ---: | ---: | ---: | ---: |
| Q3 2025 | R$ 6,430.00 | R$ 2,299.00 | R$ 4,131.00 | 2.80× |
| Q3 2026 | R$ 6,306.00 | R$ 2,280.00 | R$ 4,026.00 | 2.77× |

[Reproduce the Q3 2025–Q3 2026 comparison in SQLite](https://github.com/MauricioTaguchi/analise-renda-brasil/blob/main/dashboard/power-bi/df_ma_income_gap.sql).

## What the average measures

The simple mean across 27 federal units was **R$ 3,481.52**. It gives each state and
Distrito Federal equal weight. Estimating earnings for workers across Brazil requires survey weights.

The [Continuous PNAD survey](https://sidra.ibge.gov.br/tabela/6472) measures usual real
monthly earnings from all jobs for employed people aged 14 and over with labor income.
This comparison uses SIDRA table 6472, variable 5933. Rebuilt from the [saved snapshot](../data/raw/ibge_sidra_6472.json).
The [release manifest](../data/staging/income_by_state_quarter.manifest.json) identifies this extract.
Annual changes use one download. Changes in the reference period for prices can affect comparisons across downloads.
