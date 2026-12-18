import csv
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from src.income_pipeline import (
    build_analytics,
    load_sidra_snapshot,
    rank_latest,
    render_dashboard,
    render_summary,
    transform,
)

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "data/staging/income_by_state_quarter.csv"
POWER_BI = ROOT / "dashboard/power-bi"
QUERY = (POWER_BI / "df_ma_income_gap.sql").read_text(encoding="utf-8")


def load_income(db: sqlite3.Connection, path: Path) -> None:
    db.execute("CREATE TABLE income (quarter_code TEXT, state_code TEXT, income_real_brl TEXT)")
    with path.open(encoding="utf-8", newline="") as source:
        db.executemany(
            "INSERT INTO income VALUES (:quarter_code, :state_code, :income_real_brl)",
            csv.DictReader(source),
        )


class IncomeGapSQLTest(unittest.TestCase):
    def test_summary_and_dashboard_show_verified_pair_or_missing_baseline(self):
        snapshot = load_sidra_snapshot(ROOT / "data/raw/ibge_sidra_6472.json")
        frame = transform(snapshot)
        ranking, _ = build_analytics(frame)
        for document in (render_summary(ranking, "test"), render_dashboard(ranking)):
            for value in ("6,430.00", "2,299.00", "4,131.00", "2.80×", "6,306.00", "2,280.00",
                          "4,026.00", "2.77×", "decreased by R$ 105.00", "df_ma_income_gap.sql",
                          "Q3 2025–Q3 2026 comparison"):
                self.assertIn(value, document)
        missing = (frame["state_code"] == "21") & (frame["quarter_code"] == "202503")
        partial = rank_latest(frame.loc[~missing])
        for document in (render_summary(partial, "test"), render_dashboard(partial)):
            self.assertIn("change in the gap is unavailable", document)
            self.assertNotIn("decreased by R$ 105.00", document)

    def test_latest_pair_and_revised_historical_pair(self):
        with closing(sqlite3.connect(":memory:")) as db:
            load_income(db, STAGING)
            self.assertEqual(db.execute(QUERY).fetchall(), [
                ("202503", 6430, 2299, 4131, 2.8, None),
                ("202603", 6306, 2280, 4026, 2.77, -105),
            ])
            db.execute("DELETE FROM income WHERE quarter_code > '202601'")
            self.assertEqual(db.execute(QUERY).fetchall(), [
                ("202501", 5906, 2224, 3682, 2.66, None),
                ("202601", 6881, 2317, 4564, 2.97, 882),
            ])

    def test_archived_power_bi_pair_uses_its_own_vintage(self):
        with closing(sqlite3.connect(":memory:")) as db:
            load_income(db, POWER_BI / "snapshot_q1_2026.csv")
            self.assertEqual(db.execute(QUERY).fetchall(), [
                ("202501", 5767, 2150, 3617, 2.68, None),
                ("202601", 6720, 2240, 4480, 3.00, 863),
            ])

    def test_missing_estimates_and_zero_denominator(self):
        with closing(sqlite3.connect(":memory:")) as db:
            load_income(db, STAGING)
            db.execute("DELETE FROM income WHERE state_code = '21' AND quarter_code = '202503'")
            self.assertEqual(db.execute(QUERY).fetchall(), [
                ("202503", 6430, None, None, None, None),
                ("202603", 6306, 2280, 4026, 2.77, None),
            ])
            db.execute("UPDATE income SET income_real_brl = '0' WHERE state_code = '21' AND quarter_code = '202603'")
            self.assertIsNone(db.execute(QUERY).fetchall()[1][4])
            db.execute("UPDATE income SET income_real_brl = ' ' WHERE state_code = '21' AND quarter_code = '202603'")
            self.assertEqual(db.execute(QUERY).fetchall()[1], ("202603", 6306, None, None, None, None))
