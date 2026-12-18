"""Compare the exercise SQL and notebook on the same incomplete sample."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_missing_calendar_year_is_not_a_one_year_change():
    data = pd.read_csv(ROOT / "data/brazil_income_clean.csv")
    income = data.loc[~((data.state_code == "SP") & (data.year == 2022))]
    notebook = json.loads((ROOT / "notebooks/02_eda.ipynb").read_text(encoding="utf-8"))
    cell = next(c for c in notebook["cells"] if c["id"] == "yearly-change")
    namespace = {"income": income, "latest_year": 2023}
    exec("".join(cell["source"]), namespace)
    plotted = namespace["latest_growth"].set_index("state_code").yoy_growth_pct

    sql = (ROOT / "sql/analysis.sql").read_text(encoding="utf-8")
    query = next(q for q in sql.split(";") if " AS yoy_growth_pct" in q)
    with closing(sqlite3.connect(":memory:")) as connection:
        income.to_sql("brazil_income", connection, index=False)
        result = pd.read_sql_query(query, connection).set_index("state_code")
    assert pd.isna(result.at["SP", "previous_income_brl"])
    assert pd.isna(result.at["SP", "yoy_growth_pct"])
    assert "SP" not in plotted.index
    assert len(plotted) == 26
    assert plotted.to_dict() == pytest.approx(result.yoy_growth_pct.dropna().to_dict())


def test_sample_table_shadows_existing_data_only_in_the_exercise_session():
    schema = (ROOT / "sql/schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE brazil_income (note TEXT NOT NULL)")
        connection.execute("INSERT INTO brazil_income VALUES ('preserve this row')")
        connection.executescript(schema)
        connection.execute("INSERT INTO temp.brazil_income VALUES (2023, 'SP', 'Southeast', 100, 1, 10, 10, 100)")
        with pytest.raises(sqlite3.OperationalError, match="already exists"):
            connection.executescript(schema)
        assert connection.execute("SELECT * FROM main.brazil_income").fetchall() == [("preserve this row",)]
        assert connection.execute("SELECT year, state_code FROM brazil_income").fetchall() == [(2023, "SP")]


def test_standalone_psql_load_targets_only_the_temporary_schema():
    loader = (ROOT / "sql/load.sql").read_text(encoding="utf-8")
    commands = [line.strip() for line in loader.splitlines() if line.strip() and not line.startswith("--")]
    assert commands[0] == r"\set ON_ERROR_STOP on"
    assert len(commands) == 2
    assert commands[1].startswith(r"\copy pg_temp.brazil_income FROM ")
