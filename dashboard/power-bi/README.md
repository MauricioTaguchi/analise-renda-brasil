# Brazil Income in Power BI Desktop · Q1 2026 archive

The PBIX, PBIP, DAX and screenshots use the release ending in Q1 2026. They have not been revalidated in Desktop against the Q3 2026 series. For the current results, see the [executive summary](../../docs/EXECUTIVE_SUMMARY.md).

The [archived CSV](snapshot_q1_2026.csv) preserves the figures used in this report. Run the [Q1 regional checks](q1_2026_income_comparison.sql) against that CSV. The [earnings gap query](df_ma_income_gap.sql) finds the latest quarter in whichever single extract you load. Import the archive to reproduce the report or the [current CSV](../../data/staging/income_by_state_quarter.csv) to reproduce the updated analysis. [Compare the releases](../../docs/ARCHITECTURE.md#source-revisions).

The saved report opens on the overview with Q1 2026 selected and all regions included. The original overview and its 15 DAX checks were validated on 4 November 2026 in Power BI Desktop for Windows, version 2.159.1231.0. The DF and Maranhão page was added on 3 December 2026.

[Download the validated PBIX](BrazilIncome_Validado.pbix) · [View the report screenshot](BrazilIncome_Q1_2026.png) · [See all 15 DAX results](BrazilIncome_15_testes.png)

## Desktop results

Refresh loaded 540 state-quarter observations across 27 federal units and 20 quarters. The DAX query returned 15 rows marked `OK`, including the check for duplicate state-quarter keys. The evidence image shows the top and bottom of the same result grid, with row 8 visible in both views.

| Scope | Result |
| --- | --- |
| Q1 2026, all regions | Mean BRL 3,437.41, 27 federal units and 6.81% year-over-year growth |
| Q1 2026, Southeast | Mean BRL 3,971.50 and four federal units. The bar chart showed Espírito Santo, Minas Gerais, Rio de Janeiro and São Paulo. |
| Q1 2026, Distrito Federal | The state-filtered DAX check returned BRL 6,720.00 and one federal unit. |
| Q2 2021, all regions | The year-over-year card was blank. The snapshot starts in this quarter. |

Both slicers, all three cards, the state bar chart and the quarterly trend rendered in Desktop. Filtering to one quarter left one point on the trend. The income card abbreviates reais in thousands. The DAX grid reports the mean to two decimal places.

## Did the earnings gap between Distrito Federal and Maranhão widen?

Open the **District and Maranhão** page in the saved report. The card shows the annual change in the earnings gap, the bars compare the two state estimates, and the table gives both quarters' values, differences and ratios.

Average real monthly earnings rose in both places. Distrito Federal gained BRL 953 between the first quarters of 2025 and 2026, while Maranhão gained BRL 90. The difference between their earnings estimates widened by **BRL 863 per month**.

| Period | Distrito Federal | Maranhão | DF minus MA | DF divided by MA |
| --- | ---: | ---: | ---: | ---: |
| Q1 2025 | BRL 5,767 | BRL 2,150 | BRL 3,617 | 2.68× |
| Q1 2026 | BRL 6,720 | BRL 2,240 | BRL 4,480 | 3.00× |

To reproduce the table with the saved report, run the included **Compare_DF_MA** tab in Power BI Desktop's DAX query view. You can also paste the [standalone query](df_ma_income_gap.dax) into a new tab. The query reads the four observations from the embedded Income table by state and calendar quarter. On 3 December 2026, Power BI Desktop returned both rows shown above. The change column was blank for the initial period and BRL 863 for Q1 2026. The [SQLite query](df_ma_income_gap.sql) returns the same comparison on the archived CSV.

## Reproduce the checks

1. Open `BrazilIncome_Validado.pbix` in Power BI Desktop, or open `BrazilIncome.pbip` beside its Report and SemanticModel directories.
2. Select **Home → Refresh**. The embedded import tables use a fixed snapshot of IBGE SIDRA table 6472, variable 5933, covering Q2 2021 through Q1 2026. Refresh reloads that snapshot.
3. In DAX query view, select the **Validar_BrazilIncome** tab and run the full query. If needed, open a new query and paste the [validation DAX file](BrazilIncome.SemanticModel/DAXQueries/Validar_BrazilIncome.dax).
4. In report view, select the quarters and regions above. The Distrito Federal assertion is part of the DAX query. To see all quarters on the trend, clear the quarter slicer.

The model filters Income through the States and Quarters dimensions. The mean gives equal weight to each represented federal unit. An official national estimate requires population weights. The validated file uses the snapshot from [income pipeline commit 5810d34](https://github.com/MauricioTaguchi/analise-renda-brasil/tree/5810d34116d0e8da9ab10005c561359e73a8560a).
