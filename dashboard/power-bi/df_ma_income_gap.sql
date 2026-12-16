-- Compare the latest quarter with the same quarter one year earlier.
-- Run on one validated SIDRA extract at a time. Quarter codes use YYYYQQ.
-- The latest quarter is taken from all states, even when a state estimate is missing.
-- Source: validated IBGE/SIDRA table 6472, variable 5933, one row per UF and quarter.
-- Run from the repository root to inspect the current release. To match the archived
-- Power BI report, import dashboard/power-bi/snapshot_q1_2026.csv instead.
-- sqlite3 -header -column :memory: ".import --csv data/staging/income_by_state_quarter.csv income" ".read dashboard/power-bi/df_ma_income_gap.sql"
--
-- gap_brl = DF minus Maranhão. df_ma_ratio = DF divided by Maranhão.
-- gap_yoy_change_brl compares the two quarters shown and is blank for the baseline.
-- A missing estimate leaves its comparison blank. These are differences between
-- two state-level survey estimates, not changes in individual workers' pay.

WITH latest AS (
    SELECT MAX(CAST(quarter_code AS INTEGER)) AS q
    FROM income
    WHERE length(quarter_code) = 6
      AND quarter_code GLOB '[1-9][0-9][0-9][0-9]0[1-4]'
),
periods(quarter_code, baseline_code) AS (
    SELECT CAST(q - 100 AS TEXT), NULL FROM latest WHERE q IS NOT NULL
    UNION ALL
    SELECT CAST(q AS TEXT), CAST(q - 100 AS TEXT) FROM latest WHERE q IS NOT NULL
),
estimates AS (
    SELECT
        p.quarter_code,
        p.baseline_code,
        CAST(NULLIF(TRIM(df.income_real_brl), '') AS REAL) AS df_brl,
        CAST(NULLIF(TRIM(ma.income_real_brl), '') AS REAL) AS ma_brl
    FROM periods AS p
    LEFT JOIN income AS df ON df.quarter_code = p.quarter_code AND df.state_code = '53'
    LEFT JOIN income AS ma ON ma.quarter_code = p.quarter_code AND ma.state_code = '21'
),
gaps AS (
    SELECT *, df_brl - ma_brl AS gap_brl
    FROM estimates
)
SELECT
    g.quarter_code,
    g.df_brl,
    g.ma_brl,
    g.gap_brl,
    ROUND(g.df_brl / NULLIF(g.ma_brl, 0), 2) AS df_ma_ratio,
    g.gap_brl - baseline.gap_brl AS gap_yoy_change_brl
FROM gaps AS g
LEFT JOIN gaps AS baseline ON baseline.quarter_code = g.baseline_code
ORDER BY g.quarter_code;
