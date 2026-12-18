"""Testes offline da publicação a partir de uma resposta SIDRA salva."""

import csv
import json
from pathlib import Path

import pytest

from src.income_pipeline import PipelinePaths, load_sidra_snapshot, load_staging, run

SNAPSHOT = PipelinePaths(Path(__file__).resolve().parents[1]).raw


@pytest.fixture
def short_snapshot():
    """Cada teste recebe uma cópia em memória dos dois trimestres mais recentes."""
    header, *rows = load_sidra_snapshot(SNAPSHOT)
    periods = sorted({row["D3C"] for row in rows})[-2:]
    payload = [header, *(row for row in rows if row["D3C"] in periods)]
    return payload, periods


def test_complete_short_snapshot_is_allowed(tmp_path, short_snapshot):
    payload, periods = short_snapshot
    run(tmp_path, payload)

    with PipelinePaths(tmp_path).staging.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 54
    assert {row["quarter_code"] for row in rows} == set(periods)
    assert all(len({r["state_code"] for r in rows if r["quarter_code"] == p}) == 27 for p in periods)
    assert len(load_staging(PipelinePaths(tmp_path).staging)) == 54
    manifest = json.loads(PipelinePaths(tmp_path).manifest.read_text(encoding="utf-8"))
    assert manifest["retrieved_on"] is None


def test_all_values_missing_in_last_period_blocks_publication(tmp_path, short_snapshot):
    payload, periods = short_snapshot
    last = [row for row in payload[1:] if row["D3C"] == periods[-1]]
    assert len(last) == 27
    for row in last:
        row["V"] = "..."

    with pytest.raises(ValueError):
        run(tmp_path, payload)
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


def test_wrong_unit_cannot_be_published_as_brl(tmp_path, short_snapshot):
    payload, periods = short_snapshot
    row = next(r for r in payload[1:] if r["D3C"] == periods[-1] and r["D1C"] == "53")
    assert (row["MC"], row["MN"]) == ("38", "Reais")
    row.update(MC="2", MN="Pessoas")

    with pytest.raises(ValueError):
        run(tmp_path, payload)
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


@pytest.mark.parametrize(
    ("field", "value"),
    [("NC", "1"), ("NN", "Brasil"), ("MC", "2"), ("MN", "Pessoas"), ("D2C", "5934")],
)
def test_metadata_mismatch_preserves_previous_release(tmp_path, short_snapshot, field, value):
    payload, _ = short_snapshot
    run(tmp_path, payload)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    payload[1][field] = value
    with pytest.raises(ValueError, match="SIDRA"):
        run(tmp_path, payload)
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_empty_first_quarter_also_blocks_publication(tmp_path, short_snapshot):
    payload, periods = short_snapshot
    for row in payload[1:]:
        if row["D3C"] == periods[0]:
            row["V"] = "-"
    with pytest.raises(ValueError, match=periods[0]):
        run(tmp_path, payload)
    assert not list(tmp_path.iterdir())
