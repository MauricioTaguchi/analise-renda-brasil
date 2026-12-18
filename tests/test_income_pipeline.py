import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

from src.income_pipeline import (
    SIDRA_VARIABLE,
    STATE_CODES,
    build_analytics,
    fetch_sidra,
    format_brl,
    load_sidra_snapshot,
    rank_latest,
    render_dashboard,
    render_summary,
    run,
    transform,
    validate,
)


def sidra_row(state: str, state_code: str, quarter: str, value: str) -> dict[str, str]:
    quarter_number = int(quarter[-2:])
    return {
        "NC": "3",
        "NN": "Unidade da Federação",
        "MC": "38",
        "MN": "Reais",
        "D1N": state,
        "D1C": state_code,
        "D2C": SIDRA_VARIABLE,
        "D3C": quarter,
        "D3N": f"Source quarter {quarter_number}, {quarter[:4]}",
        "V": value,
    }


def complete_payload(quarters: tuple[str, ...] = ("202301", "202302", "202303", "202304", "202401")):
    payload: list[dict[str, str]] = [{"NC": "Territorial level code"}]
    for quarter_index, quarter in enumerate(quarters):
        for state_index, (state, code) in enumerate(STATE_CODES.items(), start=1):
            value = 2000 + state_index * 10 + quarter_index * 100
            payload.append(sidra_row(state, code, quarter, str(value)))
    return payload


class IncomePipelineTest(unittest.TestCase):
    def test_published_q1_2026_sql_matches_validated_snapshot(self) -> None:
        root = Path(__file__).resolve().parents[1]
        query = (root / "dashboard/power-bi/q1_2026_income_comparison.sql").read_text(encoding="utf-8")
        snapshot = pd.read_csv(root / "dashboard/power-bi/snapshot_q1_2026.csv", dtype=str, keep_default_na=False)

        with closing(sqlite3.connect(":memory:")) as connection:
            snapshot.to_sql("income", connection, index=False)
            rows = connection.execute(query).fetchall()

        self.assertEqual(rows, [("All federal units", 27, 3437.41), ("Southeast", 4, 3971.50)])

    def test_transform_normalizes_sidra_payload(self) -> None:
        frame = transform(
            [
                {"NC": "Territorial level code"},
                sidra_row("São Paulo", "35", "202401", "3500"),
                sidra_row("Acre", "12", "202401", "..."),
            ]
        )

        self.assertEqual(frame.loc[0, "state"], "São Paulo")
        self.assertEqual(frame.loc[0, "region"], "Southeast")
        self.assertEqual(frame.loc[0, "quarter"], "Q1 2024")
        self.assertEqual(frame.loc[0, "quarter_number"], 1)
        self.assertEqual(frame.loc[0, "income_real_brl"], 3500.0)

    def test_transform_rejects_empty_observations(self) -> None:
        with self.assertRaisesRegex(ValueError, "No valid observations"):
            transform([{"header": "only"}])

    def test_validation_accepts_complete_frame_and_rejects_duplicate(self) -> None:
        frame = transform(complete_payload(("202401",)))
        validate(frame)

        duplicate = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
        with self.assertRaisesRegex(ValueError, "Duplicate observations"):
            validate(duplicate)

    def test_validation_rejects_incomplete_latest_quarter(self) -> None:
        frame = transform(complete_payload(("202401",))).iloc[:-1]
        with self.assertRaisesRegex(ValueError, "27 Brazilian federative units"):
            validate(frame)

    def test_historical_uf_gap_stops_publication(self) -> None:
        payload = [
            row for row in complete_payload()
            if (row.get("D1N"), row.get("D3C")) != ("Acre", "202303")
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "Quarter 202303"):
                run(root, payload)
            self.assertFalse((root / "data").exists())
            self.assertFalse((root / "dashboard").exists())

    def test_validation_detects_an_entire_missing_quarter_across_year_boundary(self) -> None:
        frame = transform(complete_payload(("202303", "202401")))
        with self.assertRaisesRegex(ValueError, "2023Q4"):
            validate(frame)

    def test_swapped_codes_cannot_reverse_the_sql_comparison(self) -> None:
        payload = complete_payload()
        for row in payload[1:]:
            if row["D1C"] in {"21", "53"}:
                row["D1C"] = "53" if row["D1C"] == "21" else "21"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "Invalid IBGE code or region"):
                run(root, payload)
            self.assertEqual(list(root.iterdir()), [])

    def test_known_region_assigned_to_the_wrong_state(self) -> None:
        frame = transform(complete_payload())
        frame.loc[frame["state"] == "São Paulo", "region"] = "North"
        with self.assertRaisesRegex(ValueError, "São Paulo in 202301"):
            validate(frame)

    def test_non_finite_earnings_stop_publication(self) -> None:
        payload = complete_payload()
        payload[1]["V"] = "Infinity"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "finite"):
                run(root, payload)
            self.assertEqual(list(root.iterdir()), [])

    @patch("src.income_pipeline.fetch_sidra")
    def test_truncated_live_window_preserves_the_prior_release(self, fetch: MagicMock) -> None:
        source = Path(__file__).resolve().parents[1] / "data/raw/ibge_sidra_6472.json"
        complete = load_sidra_snapshot(source)
        fetch.return_value = [row for row in complete if row.get("D3C") != "202603"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run(root, complete)
            before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
            with self.assertRaisesRegex(ValueError, "Expected 20 quarters"):
                run(root)
            self.assertEqual(before, {p: p.read_bytes() for p in root.rglob("*") if p.is_file()})

    def test_validation_rejects_invalid_quarter(self) -> None:
        frame = transform(complete_payload(("202405",)))
        with self.assertRaisesRegex(ValueError, "calendar quarter codes"):
            validate(frame)

    def test_yoy_uses_same_calendar_quarter_even_when_history_has_a_gap(self) -> None:
        years = ("202403", "202404", "202501", "202502", "202503", "202504", "202601")
        frame = transform(complete_payload(years))
        acre = frame["state"] == "Acre"
        frame.loc[acre, "income_real_brl"] = [2000, 2100, 2200, 2300, 2400, 2500, 2600]
        for missing_quarter in ("202503", "202501"):
            with self.subTest(missing_quarter=missing_quarter):
                available = frame.loc[~(acre & (frame["quarter_code"] == missing_quarter))]
                ranking = rank_latest(available)
                latest = ranking.set_index("state").loc["Acre"]
                if missing_quarter == "202501":
                    self.assertTrue(pd.isna(latest["income_year_ago_brl"]))
                    self.assertTrue(pd.isna(latest["yoy_pct"]))
                else:
                    self.assertEqual(latest["income_year_ago_brl"], 2200)
                    self.assertEqual(latest["yoy_pct"], 18.18)

    def test_analytics_calculates_four_quarter_change(self) -> None:
        frame = transform(complete_payload())
        ranking, trend = build_analytics(frame)

        self.assertGreater(ranking.loc[ranking["state"] == "Acre", "yoy_pct"].iloc[0], 0)
        self.assertEqual(ranking.iloc[0]["rank"], 1)
        self.assertEqual(trend.iloc[-1]["quarter_code"], "202401")

    def test_renderers_create_readable_outputs(self) -> None:
        ranking, _ = build_analytics(transform(complete_payload()))

        summary = render_summary(ranking, "2026-01-01T00:00:00+00:00")
        dashboard = render_dashboard(ranking)

        self.assertIn("Executive Summary", summary)
        self.assertIn("R$", summary)
        self.assertIn("Complete ranking", dashboard)
        self.assertIn('lang="en"', dashboard)
        self.assertEqual(format_brl(1234.5), "1,234.50")

    def test_run_persists_all_layers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run(root, complete_payload())

            self.assertTrue((root / "data/raw/ibge_sidra_6472.json").exists())
            self.assertTrue((root / "data/staging/income_by_state_quarter.csv").exists())
            self.assertTrue((root / "data/analytics/latest_income_ranking.csv").exists())
            self.assertTrue((root / "docs/EXECUTIVE_SUMMARY.md").exists())
            self.assertTrue((root / "dashboard/index.html").exists())

    def test_load_sidra_snapshot_validates_saved_payload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "sidra.json"
            snapshot.write_text(json.dumps(complete_payload(("202401",))), encoding="utf-8")
            self.assertGreater(len(load_sidra_snapshot(snapshot)), 1)

            snapshot.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "snapshot does not contain enough observations"):
                load_sidra_snapshot(snapshot)

    @patch("src.income_pipeline.urllib.request.urlopen")
    def test_fetch_sidra_parses_json_and_validates_shape(self, urlopen: MagicMock) -> None:
        response = MagicMock()
        response.read.return_value = json.dumps(complete_payload(("202401",))).encode()
        urlopen.return_value.__enter__.return_value = response
        self.assertGreater(len(fetch_sidra("https://example.test")), 1)

        response.read.return_value = b"[]"
        with self.assertRaisesRegex(ValueError, "enough observations"):
            fetch_sidra("https://example.test")


if __name__ == "__main__":
    unittest.main()
