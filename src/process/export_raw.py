"""Export the raw data, exactly as collected, to one Excel workbook: the full 2025/26 season (the input to
build_dataset) and the 2026/27 season so far (the input to build_history).

Run from the project root:  python -m src.process.export_raw
Output: data/FYP_raw_data.xlsx

Its counterpart, the cleaned dataset, is data/FYP_cleaned_data.xlsx (python -m src.process.export_excel).
Nothing in the raw sheets is renamed, converted or filtered; the README sheet says what cleaning changes.
"""
import json
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font

from src.process.export_excel import (BODY_FONT, FONT, HEADER_FILL, HEADER_FONT, SECTION_FONT, THIN, TITLE_FONT,
                                      write_table)

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "FYP_raw_data.xlsx"
CUR = RAW / "history" / "2627"

SHEETS = {
    "Understat_matches_2025-26": (RAW / "understat" / "team_match_stats.csv",
                          "Understat match table, one row per match (home and away side in one row): goals, xG, "
                          "non-penalty xG, deep completions, PPDA, points. Club names in Understat's spelling."),
    "Understat_shots_2025-26": (RAW / "understat" / "shots.csv",
                        "Understat shot events: shooter, assister, minute, xG, location on a 0-1 pitch (x towards "
                        "the opponent's goal), body part, situation and result. Includes own goals."),
    "Understat_breakdowns_2025-26": (RAW / "understat" / "team_breakdowns.csv",
                             "Understat team-page splits for the whole season: shots, goals and xG by attack speed "
                             "(Fast, Normal, Standard, Slow), shot zone and situation, for and against."),
    "ESPN_match_stats_2025-26": (RAW / "espn" / "team_match_stats.csv",
                         "ESPN match box score, one row per club per match: possession, passes, crosses, long balls, "
                         "shots, tackles and more, as ESPN publishes them. Club names in ESPN's spelling."),
    "Understat_matches_2026-27": (CUR / "*" / "us_matches.csv",
                                  "CURRENT SEASON SO FAR. Same as the 2025/26 sheet. Column 'source': understat = "
                                  "Understat's numbers; espn_estimate = estimated from ESPN play-by-play because "
                                  "understat.com was down (reports/espn_fallback.md)."),
    "Understat_shots_2026-27": (CUR / "*" / "us_shots.csv",
                                "CURRENT SEASON SO FAR. Shot events; rows with source = espn_estimate come from ESPN's "
                                "play-by-play (location, outcome) with modelled xG."),
    "Understat_breakdowns_2026-27": (CUR / "*" / "us_breakdowns.csv",
                                     "CURRENT SEASON SO FAR. Understat team-page splits up to its last update, plus "
                                     "estimated fast-attack shots (source = espn_estimate) for later matches."),
    "ESPN_match_stats_2026-27": (CUR / "*" / "espn_stats.csv",
                                 "CURRENT SEASON SO FAR. ESPN box score per club per match, as ESPN publishes it."),
}


def read_raw(path: Path) -> pd.DataFrame:
    """One source table; a pattern with * reads every league folder and records the folder as 'league_folder'."""
    if "*" not in str(path):
        return pd.read_csv(path)
    files = sorted(path.parent.parent.glob(f"*/{path.name}"))
    return pd.concat([pd.read_csv(p).assign(league_folder=p.parent.name) for p in files], ignore_index=True)

CLEANING = [
    ("1. Club names", "Understat and ESPN spell clubs differently (e.g. ESPN's 'Internazionale' is Understat's 'Inter'). Every "
                      "name is mapped to one canonical name (data/reference/teams.csv)."),
    ("2. One row per club per match", "Understat's one-row-per-match table is split into a home row and an away row, "
                                      "so each club has 38 rows."),
    ("3. Shots summarised", "Shot events are counted per club per match: shots, shots on target (goals + saved) and "
                            "shots inside the penalty area. Own goals are removed (they are not the club's shots)."),
    ("4. Sources merged", "Understat and ESPN rows are joined on league + home club + away club + club (each pairing "
                          "happens once a season). All 2,280 club-matches matched, none missing."),
    ("5. Numbers typed", "ESPN values are converted to numbers; matchweek (1-38) and season half (H1 = 1-19, "
                         "H2 = 20-38) are added."),
    ("6. Per-match features", "Counts are divided by matches played (per match = per 90 for team data); ratios "
                              "(pass accuracy, shots on target %, goals per shot, box-shot share, long-ball share) "
                              "come from season totals. Result: 60 clubs x 13 features."),
    ("7. Counter-attack proxy", "Understat's season 'Fast' attack-speed shots divided by matches played."),
    ("8. Checks", "Every club has 38 matches, no missing values in the 13 features, and FBref season totals agree "
                  "(r >= 0.977, reports/phase2_crosscheck.md)."),
]


def collected_at() -> dict[str, str]:
    """Latest collection time per source, from data/raw/collection_log.jsonl."""
    out = {}
    log = RAW / "collection_log.jsonl"
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            out[e["source"]] = e["time"][:16].replace("T", " ") + " UTC"
    return out


def write_readme(ws, frames: dict[str, pd.DataFrame]) -> None:
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 110
    ws["A1"] = "FYP RAW data · Premier League, La Liga and Serie A · 2025/26 and 2026/27 (as collected, before cleaning)"
    ws["A1"].font = TITLE_FONT
    when = collected_at()
    latest = pd.to_datetime(frames["ESPN_match_stats_2026-27"]["date"], utc=True).max()
    rows = [
        ("What this is", "The data exactly as downloaded from the sources. No names changed, no rows removed, no "
                         "values converted. One exception, clearly marked: 2026/27 rows with source = espn_estimate were "
                         "estimated from ESPN while understat.com was down. The cleaned, analysis-ready version is "
                         "FYP_cleaned_data.xlsx."),
        ("Sources", "Understat (understat.com, via the soccerdata Python package) and the ESPN public API "
                    "(site.api.espn.com, match summaries)."),
        ("Collected", f"2025/26: Understat {when.get('understat', 'n/a')}, ESPN {when.get('espn', 'n/a')} · 2026/27: "
                      f"weekly, latest match {latest:%d %B %Y}"),
        ("Coverage", "2025/26: 60 clubs, 1,140 league matches (380 per league), the full season that is analysed. "
                     "2026/27 (sheets ending 2026-27): the current season so far, collected by the weekly refresh."),
    ]
    r = 3
    for k, v in rows:
        ws.cell(r, 1, k).font = Font(name=FONT, bold=True, size=10)
        c = ws.cell(r, 2, v)
        c.font, c.alignment = BODY_FONT, Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    for c, h in ((1, "Sheet"), (2, "Contents")):
        ws.cell(r, c, h).font = HEADER_FONT
        ws.cell(r, c).fill = HEADER_FILL
    r += 1
    for name, (path, desc) in SHEETS.items():
        df = frames[name]
        ws.cell(r, 1, name).font = Font(name=FONT, bold=True, size=10, color="1F4E99")
        ws.cell(r, 1).hyperlink = f"#'{name}'!A1"
        missing = int(df.isna().sum().sum())
        c = ws.cell(r, 2, f"{desc} ({len(df):,} rows x {df.shape[1]} columns; {missing:,} empty cells; "
                          f"file data/raw/{path.relative_to(RAW).as_posix()})")
        c.value = c.value.replace("/*/", "/<league>/")
        c.font, c.alignment = BODY_FONT, Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    ws.cell(r, 1, "From raw to cleaned").font = SECTION_FONT
    ws.cell(r, 2, "What python -m src.process.build_dataset does to the 2025/26 sheets (build_history does the "
                  "same for 2026/27)").font = BODY_FONT
    r += 1
    for step, text in CLEANING:
        ws.cell(r, 1, step).font = Font(name=FONT, bold=True, size=10)
        c = ws.cell(r, 2, text)
        c.font, c.alignment = BODY_FONT, Alignment(wrap_text=True, vertical="top")
        for cc in (1, 2):
            ws.cell(r, cc).border = Border(bottom=THIN)
        r += 1
    ws.freeze_panes = "A2"


def main() -> None:
    frames = {name: read_raw(path) for name, (path, _) in SHEETS.items()}
    wb = Workbook()
    write_readme(wb.active, frames)
    wb.active.title = "README"
    for name, df in frames.items():
        if "date" in df:
            df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True).dt.tz_localize(None)
        write_table(wb.create_sheet(name), df)
    wb.save(OUT)
    print(f"Saved {OUT} with sheets: {', '.join(wb.sheetnames)}")


if __name__ == "__main__":
    main()
