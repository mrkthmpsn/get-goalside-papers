"""Download StatsBomb's matches with goalside, and write the shots and passes the other scripts read.

Covers the 17 competition-seasons in the paper, 2,844 matches. Files already downloaded and matches already
converted are left as they are, so a run that stops part-way can be started again. Everything the other
scripts need is written to data/ in this folder, so this is the only script that reads goalside's tables.

    uv run python papers/008-shots-on-target/load_data.py
"""

import gzip
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import polars as pl

from goalside import data_dir
from goalside.statsbomb.event_types import EventType
from goalside.statsbomb.events import (
    convert_events,
    download_events,
    scan_events,
    scan_related_events,
    scan_shot_freeze_frames,
)
from goalside.statsbomb.matches import convert_matches, download_matches, scan_matches

DATA = Path(__file__).parent / "data"
# StatsBomb's competition and season IDs.
SEASONS = [(37, 4), (37, 42), (37, 90), (37, 281), (182, 281), (49, 107), (135, 281), (131, 281), (72, 107),
           (53, 315), (2, 44), (2, 27), (11, 27), (12, 27), (7, 27), (43, 106), (9, 27)]
LINKED = {EventType.GOALKEEPER.id: "Goal Keeper", EventType.BLOCK.id: "Block"}


def in_seasons():
    return pl.any_horizontal([(pl.col("competition_id") == c) & (pl.col("season_id") == s) for c, s in SEASONS])


def converted(match_id):
    """Whether a match has all three event tables. The freeze frames are written last."""
    return (data_dir() / "statsbomb" / "tables" / "shot_freeze_frames" / f"match_id={match_id}" / "part-0.parquet").exists()


def load_matches():
    """Download and convert the matches, and return their information."""
    for competition, season in SEASONS:
        download_matches(competition, season)
        convert_matches(competition, season)
    matches = scan_matches().filter(in_seasons()).collect()
    ids = [m for m in sorted(matches["match_id"]) if not converted(m)]
    print(f"{len(matches):,} matches, {len(ids):,} to load", flush=True)
    with ThreadPoolExecutor(8) as threads:
        for n, _ in enumerate(threads.map(download_events, ids), 1):
            if n % 500 == 0:
                print(f"  downloaded {n:,}", flush=True)
    with ProcessPoolExecutor() as processes:
        for n, _ in enumerate(processes.map(convert_events, ids, chunksize=8), 1):
            if n % 500 == 0:
                print(f"  converted {n:,}", flush=True)
    return matches


def number(value, places=6):
    """A published number, without the extra digits of the tables' 32-bit floats."""
    return None if value is None else round(value, places)


def write(filename, rows):
    with gzip.open(DATA / filename, "wt", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{filename}: {len(rows):,} rows")


def shot_rows(matches):
    """One row per shot, with the goalkeeper event and blocks it is linked to."""
    of_paper = pl.col("match_id").is_in(matches["match_id"].to_list())
    events = scan_events().filter(of_paper).with_columns(seconds=pl.col("timestamp").dt.total_milliseconds() / 1000)
    shots = (
        events.filter(pl.col("type_id") == EventType.SHOT.id)
        .select("match_id", "index", "id", "period", "seconds", "player_id", "player_name", "location_x", "location_y", "duration",
                "shot_end_location_x", "shot_end_location_y", "shot_end_location_z", "shot_outcome_name", "shot_body_part_name",
                "shot_technique_name", "shot_type_name", "shot_first_time", "shot_deflected", "shot_statsbomb_xg")
        .sort("match_id", "index")
        .collect()
    )
    other = events.filter(pl.col("type_id").is_in(list(LINKED))).select(
        "match_id", "type_id", "player_id", "player_name", "team_name", "seconds", "goalkeeper_outcome_name", related_event_id="id")
    links = scan_related_events().filter(of_paper).join(other, on=["match_id", "related_event_id"]).collect()
    linked = defaultdict(list)
    for r in links.iter_rows(named=True):
        linked[r["event_id"]].append(r)
    frames = defaultdict(list)
    for r in scan_shot_freeze_frames().filter(of_paper).sort("match_id", "event_id", "freeze_frame_index").collect().iter_rows(named=True):
        frames[r["event_id"]].append(
            dict(location=[number(r["location_x"], 4), number(r["location_y"], 4)], teammate=r["teammate"], position=dict(name=r["position_name"])))
    about = {m["match_id"]: m for m in matches.iter_rows(named=True)}
    rows = []
    for s in shots.iter_rows(named=True):
        found, match = linked[s["id"]], about[s["match_id"]]
        keeper = next((e for e in found if e["type_id"] == EventType.GOALKEEPER.id), None)
        after = lambda e: round(e["seconds"] - s["seconds"], 3)
        rows.append(
            dict(
                event_id=s["id"],
                match_id=s["match_id"],
                competition=match["competition_name"],
                season=match["season_name"],
                gender=match["home_team_gender"],
                date=str(match["match_date"]),
                period=s["period"],
                player_id=s["player_id"],
                player=s["player_name"],
                x=number(s["location_x"], 4),
                y=number(s["location_y"], 4),
                end=[number(s[f"shot_end_location_{a}"], 4) for a in "xyz" if s[f"shot_end_location_{a}"] is not None],
                outcome=s["shot_outcome_name"],
                body_part=s["shot_body_part_name"],
                technique=s["shot_technique_name"],
                type=s["shot_type_name"],
                first_time=bool(s["shot_first_time"]),
                deflected=bool(s["shot_deflected"]),
                duration=number(s["duration"]),
                start=s["seconds"],
                xg=number(s["shot_statsbomb_xg"], 8),
                freeze_frame=frames.get(s["id"]),
                keeper_id=keeper and keeper["player_id"],
                keeper=keeper and keeper["player_name"],
                keeper_outcome=keeper and keeper["goalkeeper_outcome_name"],
                keeper_team=keeper and keeper["team_name"],
                keeper_time=keeper and after(keeper),
                block_times=[after(e) for e in found if e["type_id"] == EventType.BLOCK.id],
            )
        )
    return rows


def pass_rows(matches):
    """How many passes each player made with each part of the body."""
    counts = (
        scan_events()
        .filter(pl.col("match_id").is_in(matches["match_id"].to_list()), pl.col("type_id") == EventType.PASS.id)
        .select("player_id", "player_name", pl.col("pass_body_part_name").cast(pl.String).fill_null("not recorded"))
        .group_by("player_id", "pass_body_part_name")
        .agg(pl.len(), pl.col("player_name").first())
        .sort("player_id", "pass_body_part_name")
        .collect()
    )
    passes, names = defaultdict(Counter), {}
    for r in counts.iter_rows(named=True):
        passes[r["player_id"]][r["pass_body_part_name"]] = r["len"]
        names[r["player_id"]] = r["player_name"]
    return [dict(player_id=p, player=names[p], passes=dict(c)) for p, c in passes.items()]


def main():
    DATA.mkdir(exist_ok=True)
    matches = load_matches()
    write("shots.jsonl.gz", shot_rows(matches))
    write("foot_passes.jsonl.gz", pass_rows(matches))
    for (competition, season), group in sorted(matches.group_by("competition_name", "season_name")):
        print(f"  {competition} {season}: {len(group)}")


if __name__ == "__main__":
    main()
