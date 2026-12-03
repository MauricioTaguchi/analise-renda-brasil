import csv
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from src.income_pipeline import (
    build_analytics,
    load_sidra_snapshot,
    render_dashboard,
    render_summary,
    transform,
)

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "data/staging/income_by_state_quarter.csv"
QUERY = ROOT / "dashboard/power-bi/df_ma_income_gap.sql"


class IncomeGapSQLTest(unittest.TestCase):
    def test_summary_and_dashboard_show_verified_pair_or_missing_baseline(self):
        snapshot = load_sidra_snapshot(ROOT / "data/raw/ibge_sidra_6472.json")
        frame = transform(snapshot)
        ranking, _ = build_analytics(frame)
        for document in (render_summary(ranking, "test"), render_dashboard(ranking)):
            for value in ("5,767.00", "2,150.00", "3,617.00", "2.68×", "6,720.00", "2,240.00",
                          "4,480.00", "3.00×", "increased by R$ 863.00", "df_ma_income_gap.sql"):
                self.assertIn(value, document)
        missing = (frame["state_code"] == "21") & (frame["quarter_code"] == "202501")
        partial, _ = build_analytics(frame.loc[~missing])
        for document in (render_summary(partial, "test"), render_dashboard(partial)):
            self.assertIn("change in the gap is unavailable", document)
            self.assertNotIn("increased by R$ 863.00", document)

    def test_published_values_and_missing_baseline(self):
        with STAGING.open(encoding="utf-8", newline="") as source:
            rows = [
                (row["quarter_code"], row["state_code"], row["income_real_brl"])
                for row in csv.DictReader(source)
            ]
        sql = QUERY.read_text(encoding="utf-8")
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE income (quarter_code TEXT, state_code TEXT, income_real_brl TEXT)")
            connection.executemany("INSERT INTO income VALUES (?, ?, ?)", rows)
            self.assertEqual(connection.execute(sql).fetchall(), [
                ("202501", 5767, 2150, 3617, 2.68, None),
                ("202601", 6720, 2240, 4480, 3.00, 863),
            ])

            # The current pair is still valid when an earlier state's estimate is missing.
            connection.execute("DELETE FROM income WHERE state_code = '21' AND quarter_code = '202501'")
            self.assertEqual(connection.execute(sql).fetchall(), [
                ("202501", 5767, None, None, None, None),
                ("202601", 6720, 2240, 4480, 3.00, None),
            ])
