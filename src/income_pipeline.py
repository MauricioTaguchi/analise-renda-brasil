from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from src.forecast import TEST_QUARTERS, TRAINING_QUARTERS, forecast_csv, predict

SIDRA_TABLE = "6472"
SIDRA_VARIABLE = "5933"
SIDRA_LEVEL = "3"
SIDRA_UNIT = "38"
WINDOW_QUARTERS = 20
ROOT = Path(__file__).resolve().parents[1]
RELEASES = json.loads((ROOT / "data/releases.json").read_text(encoding="utf-8"))
GAP_SQL = "https://github.com/MauricioTaguchi/analise-renda-brasil/blob/main/dashboard/power-bi/df_ma_income_gap.sql"
SIDRA_URL = (
    f"https://apisidra.ibge.gov.br/values/t/{SIDRA_TABLE}/n3/all/v/{SIDRA_VARIABLE}/p/last%20{WINDOW_QUARTERS}?formato=json"
)

# The SQL comparison uses the IBGE codes. The Python report uses the names.
# Check both against the same reference before publishing either result.
FEDERATIVE_UNITS = {
    "Rondônia": ("11", "North"),
    "Acre": ("12", "North"),
    "Amazonas": ("13", "North"),
    "Roraima": ("14", "North"),
    "Pará": ("15", "North"),
    "Amapá": ("16", "North"),
    "Tocantins": ("17", "North"),
    "Maranhão": ("21", "Northeast"),
    "Piauí": ("22", "Northeast"),
    "Ceará": ("23", "Northeast"),
    "Rio Grande do Norte": ("24", "Northeast"),
    "Paraíba": ("25", "Northeast"),
    "Pernambuco": ("26", "Northeast"),
    "Alagoas": ("27", "Northeast"),
    "Sergipe": ("28", "Northeast"),
    "Bahia": ("29", "Northeast"),
    "Minas Gerais": ("31", "Southeast"),
    "Espírito Santo": ("32", "Southeast"),
    "Rio de Janeiro": ("33", "Southeast"),
    "São Paulo": ("35", "Southeast"),
    "Paraná": ("41", "South"),
    "Santa Catarina": ("42", "South"),
    "Rio Grande do Sul": ("43", "South"),
    "Mato Grosso do Sul": ("50", "Central-West"),
    "Mato Grosso": ("51", "Central-West"),
    "Goiás": ("52", "Central-West"),
    "Distrito Federal": ("53", "Central-West"),
}
STATE_CODES = {name: code for name, (code, _) in FEDERATIVE_UNITS.items()}
REGIONS = {name: region for name, (_, region) in FEDERATIVE_UNITS.items()}


@dataclass(frozen=True)
class PipelinePaths:
    root: Path

    @property
    def raw(self) -> Path:
        return self.root / "data" / "raw" / "ibge_sidra_6472.json"

    @property
    def staging(self) -> Path:
        return self.root / "data" / "staging" / "income_by_state_quarter.csv"

    @property
    def manifest(self) -> Path:
        return self.staging.with_suffix(".manifest.json")

    @property
    def ranking(self) -> Path:
        return self.root / "data" / "analytics" / "latest_income_ranking.csv"

    @property
    def trend(self) -> Path:
        return self.root / "data" / "analytics" / "national_income_trend.csv"

    @property
    def forecast(self) -> Path:
        return self.root / "data" / "analytics" / "forecast_backtest.csv"

    @property
    def summary(self) -> Path:
        return self.root / "docs" / "EXECUTIVE_SUMMARY.md"

    @property
    def dashboard(self) -> Path:
        return self.root / "dashboard" / "index.html"


def fetch_sidra(url: str = SIDRA_URL) -> list[dict[str, str]]:
    request = urllib.request.Request(url, headers={"User-Agent": "portfolio-data-pipeline/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list) or len(payload) < 2:
        raise ValueError("The SIDRA API did not return enough observations.")
    return payload


def load_sidra_snapshot(path: Path) -> list[dict[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or len(payload) < 2:
        raise ValueError("The SIDRA snapshot does not contain enough observations.")
    return payload


def raw_json(payload: list[dict[str, str]]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def staging_sha256(frame: pd.DataFrame) -> str:
    """Ignore row order and platform line endings when checking a complete extract."""
    ordered = frame.sort_values(["quarter_code", "state_code"])
    return sha256(ordered.to_csv(index=False, lineterminator="\n"))


def published_quarters() -> dict[str, set[str]]:
    """Map each exact quarter to all registered snapshots that contain it."""
    sources: dict[str, set[str]] = {}
    if not RELEASES:
        raise ValueError("The SIDRA release register is empty.")
    for release in RELEASES:
        path = ROOT / release["staging_path"]
        if not path.is_file():
            raise ValueError(f"Missing SIDRA reference: {path}")
        panel = pd.read_csv(path)
        if staging_sha256(panel) != release["staging_sha256"]:
            raise ValueError(f"Changed SIDRA reference: {path}")
        for _, quarter in panel.groupby("quarter_code"):
            sources.setdefault(staging_sha256(quarter), set()).add(release["raw_sha256"])
    return sources


def check_source(frame: pd.DataFrame) -> None:
    fingerprint = staging_sha256(frame)
    expected = frame.attrs.get("staging_sha256")
    registered = any(fingerprint == release["staging_sha256"] for release in RELEASES)
    if (expected is None and not registered) or (expected is not None and expected != fingerprint):
        raise ValueError("Panel does not match a single source extract. Rebuild it from one SIDRA response.")
    # Read the registered files on every check, even after another successful run.
    known = published_quarters()
    if registered:
        return
    # The input JSON itself may have been assembled from more than one download.
    matches = [known.get(staging_sha256(group)) for _, group in frame.groupby("quarter_code")]
    identified = [sources for sources in matches if sources]
    if identified and not set.intersection(*identified):
        raise ValueError("Whole quarters from different SIDRA releases were combined.")


def transform(payload: list[dict[str, str]]) -> pd.DataFrame:
    records = []
    periods = set()
    for row in payload[1:]:
        if row.get("D2C") != SIDRA_VARIABLE:
            raise ValueError(f"Expected SIDRA variable {SIDRA_VARIABLE} in every observation.")
        if row.get("NC") != SIDRA_LEVEL or row.get("NN") != "Unidade da Federação":
            raise ValueError("Expected SIDRA territorial level 3 (Unidade da Federação).")
        if row.get("MC") != SIDRA_UNIT or row.get("MN") != "Reais":
            raise ValueError("Expected SIDRA unit 38 (Reais).")
        quarter_code = str(row["D3C"])
        periods.add(quarter_code)
        value = str(row.get("V", "")).strip()
        if value in {"", "-", "..."}:
            continue
        state = str(row["D1N"]).strip()
        records.append(
            {
                "quarter_code": quarter_code,
                "quarter": f"Q{int(quarter_code[-2:])} {quarter_code[:4]}",
                "year": int(quarter_code[:4]),
                "quarter_number": int(quarter_code[-2:]),
                "state_code": str(row["D1C"]).zfill(2),
                "state": state,
                "region": REGIONS.get(state, "Unclassified"),
                "income_real_brl": float(value),
                "source_table": SIDRA_TABLE,
                "source_variable": SIDRA_VARIABLE,
            }
        )
    frame = pd.DataFrame.from_records(records)
    if frame.empty:
        raise ValueError("No valid observations were found.")
    empty_periods = periods.difference(frame["quarter_code"])
    if empty_periods:
        raise ValueError(f"No usable observations for quarter(s): {', '.join(sorted(empty_periods))}")
    frame = frame.sort_values(["quarter_code", "state_code"]).reset_index(drop=True)
    # A subsequent append, splice or edit must invalidate this single-response panel.
    frame.attrs["staging_sha256"] = staging_sha256(frame)
    return frame


def validate(frame: pd.DataFrame) -> None:
    required = {
        "quarter_code",
        "state_code",
        "state",
        "region",
        "income_real_brl",
        "source_table",
        "source_variable",
    }
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if frame[list(required)].isnull().any().any():
        raise ValueError("The staging layer contains null values in required fields.")
    if not (
        frame["source_table"].astype(str).eq(SIDRA_TABLE).all()
        and frame["source_variable"].astype(str).eq(SIDRA_VARIABLE).all()
    ):
        raise ValueError(f"Expected SIDRA table {SIDRA_TABLE}, variable {SIDRA_VARIABLE}.")
    if not frame["income_real_brl"].map(math.isfinite).all():
        raise ValueError("Earnings must be finite.")
    if (frame["income_real_brl"] <= 0).any():
        raise ValueError("Non-positive income values were found.")
    if frame.duplicated(["quarter_code", "state_code"]).any():
        raise ValueError("Duplicate observations were found for the same federative unit and quarter.")
    quarter_codes = frame["quarter_code"].astype(str)
    if frame.empty or not quarter_codes.str.fullmatch(r"[1-9][0-9]{3}0[1-4]").all():
        raise ValueError("Expected calendar quarter codes in YYYY01 to YYYY04 format.")
    # A completely absent quarter has no rows and would escape a group-by coverage check.
    periods = pd.PeriodIndex.from_fields(
        year=quarter_codes.str[:4].astype(int), quarter=quarter_codes.str[-1].astype(int), freq="Q-DEC"
    ).unique()
    missing_periods = pd.period_range(periods.min(), periods.max(), freq="Q-DEC").difference(periods)
    if not missing_periods.empty:
        raise ValueError(f"Missing calendar quarter(s): {', '.join(map(str, missing_periods))}")
    for code, quarter in frame.groupby("quarter_code"):
        if set(quarter["state"]) != REGIONS.keys() or quarter["state_code"].nunique() != len(REGIONS):
            raise ValueError(f"Quarter {code} does not contain all 27 Brazilian federative units.")
    # A repeated swap passes uniqueness and historical consistency checks.
    wrong_code = frame["state_code"].astype(str).ne(frame["state"].map(STATE_CODES))
    wrong_region = frame["region"].ne(frame["state"].map(REGIONS))
    mismatched = wrong_code | wrong_region
    if mismatched.any():
        row = frame.loc[mismatched].iloc[0]
        raise ValueError(
            f"Invalid IBGE code or region for {row['state']} in {row['quarter_code']}: "
            f"received {row['state_code']} / {row['region']}."
        )
    check_source(frame)


def rank_latest(frame: pd.DataFrame) -> pd.DataFrame:
    """Match prior-year values by calendar quarter, leaving unavailable comparisons blank."""
    quarter_codes = frame["quarter_code"].astype(str)
    latest_code = quarter_codes.max()
    prior_code = f"{int(latest_code[:4]) - 1:04d}{latest_code[-2:]}"
    ranking = frame.loc[quarter_codes == latest_code].sort_values("state_code").copy()
    prior = frame.loc[quarter_codes == prior_code].set_index("state_code")["income_real_brl"]
    ranking["income_year_ago_brl"] = ranking["state_code"].map(prior)
    ranking["yoy_pct"] = ((ranking["income_real_brl"] / ranking["income_year_ago_brl"] - 1) * 100).round(2)
    ranking["rank"] = ranking["income_real_brl"].rank(method="dense", ascending=False).astype(int)
    return ranking.sort_values("rank")


def build_analytics(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    validate(frame)
    ranking = rank_latest(frame)
    trend = (
        frame.groupby(["quarter_code", "quarter"], as_index=False)
        .agg(
            simple_average_brl=("income_real_brl", "mean"),
            median_brl=("income_real_brl", "median"),
            min_brl=("income_real_brl", "min"),
            max_brl=("income_real_brl", "max"),
        )
        .sort_values("quarter_code")
    )
    for column in ["simple_average_brl", "median_brl", "min_brl", "max_brl"]:
        trend[column] = trend[column].round(2)
    return ranking, trend


def format_brl(value: float) -> str:
    return f"{value:,.2f}"


def df_ma_comparison(ranking: pd.DataFrame) -> tuple[str, list[tuple[str, ...]]]:
    """Display the two survey estimates for the latest quarter and its calendar-year baseline."""
    earnings = ranking.set_index("state")
    df, ma = earnings.loc["Distrito Federal"], earnings.loc["Maranhão"]
    current = (df["income_real_brl"], ma["income_real_brl"])
    prior = (df["income_year_ago_brl"], ma["income_year_ago_brl"])
    year, quarter = int(df["year"]), int(df["quarter_number"])
    rows = []
    for label, (df_value, ma_value) in ((f"Q{quarter} {year - 1}", prior), (f"Q{quarter} {year}", current)):
        gap = df_value - ma_value
        money = tuple(f"R$ {format_brl(value)}" if pd.notna(value) else "—" for value in (df_value, ma_value, gap))
        ratio = f"{df_value / ma_value:.2f}×" if pd.notna(gap) else "—"
        rows.append((label, *money, ratio))
    change = (current[0] - current[1]) - (prior[0] - prior[1])
    if pd.isna(change):
        finding = "A prior-year estimate is missing, so the change in the gap is unavailable."
    elif change == 0:
        finding = "The difference in real monthly earnings was unchanged from the same quarter a year earlier."
    else:
        direction = "increased" if change > 0 else "decreased"
        finding = f"The gap in real monthly earnings between Distrito Federal and Maranhão {direction} by R$ {format_brl(abs(change))}."
    return finding, rows


def render_summary(ranking: pd.DataFrame, extracted_at: str | None) -> str:
    source_note = f"Extracted at **{extracted_at}** (UTC)." if extracted_at else "Rebuilt from the [saved snapshot](../data/raw/ibge_sidra_6472.json)."
    highest = ranking.iloc[0]
    lowest = ranking.iloc[-1]
    average = ranking["income_real_brl"].mean()
    valid_yoy = ranking.dropna(subset=["yoy_pct"]).sort_values("yoy_pct", ascending=False)
    growth_line = ""
    if not valid_yoy.empty:
        growth = valid_yoy.iloc[0]
        growth_line = (
            f"The highest annual rate of change was **{growth['yoy_pct']:.2f}%** "
            f"in **{growth['state']}**."
        )
    comparison, gap_rows = df_ma_comparison(ranking)
    gap_table = "\n".join("| " + " | ".join(row) + " |" for row in gap_rows)
    return f"""# Executive Summary · Real monthly earnings in {highest["quarter"]}

IBGE reported the highest average in **{highest["state"]}** (R$ {format_brl(highest["income_real_brl"])})
and the lowest in **{lowest["state"]}** (R$ {format_brl(lowest["income_real_brl"])}).
{growth_line}

## How did the earnings gap between DF and Maranhão change?

{comparison}

| Quarter | Distrito Federal | Maranhão | DF minus MA | DF / MA |
| --- | ---: | ---: | ---: | ---: |
{gap_table}

[Reproduce the {gap_rows[0][0]}–{gap_rows[1][0]} comparison in SQLite]({GAP_SQL}).

## What the average measures

The simple mean across 27 federal units was **R$ {format_brl(average)}**. It gives each state and
Distrito Federal equal weight. Estimating earnings for workers across Brazil requires survey weights.

The [Continuous PNAD survey](https://sidra.ibge.gov.br/tabela/{SIDRA_TABLE}) measures usual real
monthly earnings from all jobs for employed people aged 14 and over with labor income.
This comparison uses SIDRA table {SIDRA_TABLE}, variable {SIDRA_VARIABLE}. {source_note}
The [release manifest](../data/staging/income_by_state_quarter.manifest.json) identifies this extract.
Annual changes use one download. Changes in the reference period for prices can affect comparisons across downloads.
"""


def render_dashboard(ranking: pd.DataFrame) -> str:
    top = ranking.head(10)
    max_value = float(top["income_real_brl"].max())
    bars = "".join(
        f'<div class="bar-row"><span>{escape(row.state)}</span>'
        f'<div class="track"><div class="bar" style="width:{row.income_real_brl / max_value * 100:.1f}%"></div></div>'
        f"<strong>R$ {format_brl(row.income_real_brl)}</strong></div>"
        for row in top.itertuples()
    )
    rows = "".join(
        f"<tr><td>{int(row.rank)}</td><td>{escape(row.state)}</td><td>{escape(row.region)}</td>"
        f"<td>R$ {format_brl(row.income_real_brl)}</td><td>{'—' if pd.isna(row.yoy_pct) else f'{row.yoy_pct:.2f}%'}</td></tr>"
        for row in ranking.itertuples()
    )
    latest = escape(str(ranking.iloc[0]["quarter"]))
    comparison, gap_rows = df_ma_comparison(ranking)
    gap_table = "".join(
        f'<tr><th scope="row">{escape(label)}</th>' + "".join(f"<td>{escape(cell)}</td>" for cell in values) + "</tr>"
        for label, *values in gap_rows
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Income by Federative Unit — Continuous PNAD</title>
<style>body{{font-family:Inter,system-ui,sans-serif;margin:0;background:#07111f;color:#e7eef8}}main{{max-width:1100px;margin:auto;padding:40px 20px}}.eyebrow{{color:#67e8f9;text-transform:uppercase;letter-spacing:.12em}}h1{{font-size:clamp(2rem,5vw,4rem);margin:.3rem 0}}.card{{background:#0f1d2f;border:1px solid #24364d;border-radius:18px;padding:24px;margin:22px 0}}.bar-row{{display:grid;grid-template-columns:170px 1fr 120px;gap:14px;align-items:center;margin:12px 0}}.track{{height:16px;background:#1c2d43;border-radius:99px;overflow:hidden}}.bar{{height:100%;background:linear-gradient(90deg,#22d3ee,#38bdf8);border-radius:99px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:12px;border-bottom:1px solid #24364d;text-align:left}}small{{color:#9fb1c7}}@media(max-width:650px){{main{{padding:28px 14px}}.card{{padding:18px 14px}}.bar-row{{grid-template-columns:90px 1fr 88px;gap:8px;font-size:.78rem}}.table-wrap{{overflow:auto}}th,td{{padding:8px 4px;font-size:.75rem}}}}
@media(max-width:375px){{
  main{{padding-inline:8px}}
  .table-wrap{{padding-inline:8px}}
  th,td{{padding-inline:2px}}
}}
</style></head>
<body><main><p class="eyebrow">IBGE SIDRA · table {SIDRA_TABLE}</p><h1>Real income by Brazilian federative unit</h1><p>{latest} · Average real monthly earnings from all jobs across Brazil’s 26 states and Distrito Federal.</p>
<section class="card table-wrap" aria-labelledby="df-ma-title"><h2 id="df-ma-title">How did the earnings gap between DF and Maranhão change?</h2>
<p>{escape(comparison)}</p><table><caption>Average real monthly labor earnings by quarter</caption>
<thead><tr><th scope="col">Quarter</th><th scope="col">Distrito Federal</th><th scope="col">Maranhão</th><th scope="col">DF minus MA</th><th scope="col">DF / MA</th></tr></thead><tbody>{gap_table}</tbody></table>
<p><a style="color:#67e8f9" href="{GAP_SQL}">SQL for the {gap_rows[0][0]}–{gap_rows[1][0]} comparison</a></p></section>
<section class="card"><h2>Top 10 federative units</h2>{bars}</section><section class="card table-wrap"><h2>Complete ranking</h2><table><thead><tr><th scope="col">Rank</th><th scope="col">Unit</th><th scope="col">Region</th><th scope="col">Income</th><th scope="col">YoY</th></tr></thead><tbody>{rows}</tbody></table></section>
<small>Annual changes compare the same calendar quarter one year apart. A dash means the earlier estimate is unavailable. The estimates come from IBGE Continuous PNAD, table {SIDRA_TABLE}, variable {SIDRA_VARIABLE}.</small></main></body></html>"""


def release_manifest(frame: pd.DataFrame, raw: str, extracted_at: str | None) -> dict:
    raw_digest = sha256(raw)
    known = next((release for release in RELEASES if release["raw_sha256"] == raw_digest), {})
    panel_digest = staging_sha256(frame)
    if known and panel_digest != known["staging_sha256"]:
        raise ValueError("The staging data differs from the registered SIDRA release.")
    manifest = {
        "source_url": SIDRA_URL if known or extracted_at else None,
        "territorial_level": SIDRA_LEVEL,
        "unit_code": SIDRA_UNIT,
        "retrieved_on": extracted_at[:10] if extracted_at else known.get("retrieved_on"),
        "price_reference_period": known.get("price_reference_period"),
        "first_quarter": frame["quarter_code"].min(),
        "last_quarter": frame["quarter_code"].max(),
        "observations": len(frame),
        "raw_sha256": raw_digest,
        "staging_sha256": panel_digest,
    }
    if extracted_at:
        manifest["retrieved_at_utc"] = extracted_at
    return manifest


def load_staging(path: Path) -> pd.DataFrame:
    """Verify a generated CSV against its source, or accept a registered standalone release."""
    frame = pd.read_csv(path)
    manifest_path = path.with_suffix(".manifest.json")
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw_path = path.parent.parent / "raw" / "ibge_sidra_6472.json"
        payload = load_sidra_snapshot(raw_path)
        raw = raw_json(payload)
        if not isinstance(manifest, dict) or sha256(raw) != manifest.get("raw_sha256"):
            raise ValueError("The saved SIDRA response differs from the release manifest.")
        retrieved_at = manifest.get("retrieved_at_utc")
        if retrieved_at is not None and (
            not isinstance(retrieved_at, str) or datetime.fromisoformat(retrieved_at).tzinfo != UTC
        ):
            raise ValueError("A live retrieval time must be in UTC.")
        expected = release_manifest(transform(payload), raw, retrieved_at)
        if expected != manifest:
            raise ValueError("The release manifest does not match the source observations.")
        frame.attrs["staging_sha256"] = expected["staging_sha256"]
    validate(frame)
    return frame


def matches_edition(root: Path, files: dict[Path, str]) -> bool:
    if not (root / "release.json").is_file():
        return False
    existing = {p.relative_to(root) for p in root.rglob("*") if p.is_file()}
    return existing == files.keys() and all(
        (root / name).read_bytes() == text.encode("utf-8") for name, text in files.items()
    )


def publish(root: Path, files: dict[Path, str]) -> None:
    """Publish a complete directory in one rename. Existing editions are immutable."""
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        raise FileExistsError(f"Expected a new directory for this edition: {root}")
    if any((parent / "release.json").is_file() for parent in root.resolve().parents):
        raise FileExistsError("Choose a directory outside the published edition.")
    if root.exists() and any(root.iterdir()):
        if matches_edition(root, files):
            return
        raise FileExistsError(f"Refusing to replace an existing edition. Choose a new --root: {root}")

    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root.parent, prefix=".income-") as directory:
        pending = Path(directory)
        for name, text in files.items():
            path = pending / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        if not matches_edition(pending, files):
            raise OSError("Incomplete write. The new edition was not published.")
        load_staging(PipelinePaths(pending).staging)
        # Windows cannot rename a directory over an existing empty directory.
        empty_target = os.name == "nt" and root.is_dir()
        if empty_target:
            root.rmdir()  # Fails if a concurrent publisher populated it.
        try:
            pending.rename(root)
        except OSError:
            if empty_target:
                root.mkdir(exist_ok=True)
            raise


def run(root: Path | None, payload: list[dict[str, str]] | None = None) -> Path:
    # A local rebuild must not present its execution time as the original retrieval time.
    extracted_at = None
    live_request = payload is None
    if live_request:
        payload = fetch_sidra()
        extracted_at = datetime.now(UTC).isoformat()
    frame = transform(payload)
    if live_request and frame["quarter_code"].nunique() != WINDOW_QUARTERS:
        raise ValueError(f"Expected {WINDOW_QUARTERS} quarters in the SIDRA response.")
    ranking, trend = build_analytics(frame)
    raw = raw_json(payload)
    manifest = release_manifest(frame, raw, extracted_at)

    paths = PipelinePaths(Path("."))
    files = {
        paths.raw: raw,
        paths.staging: frame.to_csv(index=False, lineterminator="\n"),
        paths.manifest: json.dumps(manifest, indent=2) + "\n",
        paths.ranking: ranking.to_csv(index=False, lineterminator="\n"),
        paths.trend: trend.to_csv(index=False, lineterminator="\n"),
        paths.summary: render_summary(ranking, extracted_at),
        paths.dashboard: render_dashboard(ranking),
    }
    if frame["quarter_code"].nunique() >= TRAINING_QUARTERS + TEST_QUARTERS:
        files[paths.forecast] = forecast_csv(predict(frame))

    index = {
        "staging_sha256": manifest["staging_sha256"],
        "forecast_quarters": TEST_QUARTERS if paths.forecast in files else 0,
        "sha256": {name.as_posix(): sha256(text) for name, text in files.items()},
    }
    release = json.dumps(index, indent=2) + "\n"
    files[Path("release.json")] = release
    if root is None:
        root = ROOT / "build" / f"{manifest['last_quarter']}-{sha256(release)[:16]}"
    publish(root, files)
    return root


def main() -> None:
    parser = argparse.ArgumentParser(description="Build quarterly earnings tables and a report from SIDRA or a saved response.")
    parser.add_argument("--root", type=Path, help="New output directory. Defaults to a versioned path under build/.")
    parser.add_argument(
        "--input",
        type=Path,
        help="Read a saved SIDRA JSON snapshot instead of calling the public API.",
    )
    args = parser.parse_args()
    payload = load_sidra_snapshot(args.input.resolve()) if args.input else None
    print(run(args.root, payload))


if __name__ == "__main__":
    main()
