"""Collect MLB / MiLB season batting lines for bridge players (players who moved between leagues).

Run on your own machine (this sandbox has no internet access, so this script has NOT been executed here).
    pip install requests pandas pybaseball
    python collect_bridge_stats.py bridge_players.csv out_mlb_milb_stats.csv

Input  : bridge_players.csv (same columns as bridge_players_template.csv). mlbam_id may be blank;
         the script then looks it up from the Chadwick register via pybaseball.playerid_lookup.
Output : one row per player x season x level, columns matching bridge_season_stats_template.csv.
         KBO and NPB lines are NOT collected here (no public API) - enter them from the official record pages
         into the same template and keep source_url for every row.

Data source: MLB Stats API (statsapi.mlb.com). Check its terms of use before running; keep the request rate low.
"""
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import requests

API = 'https://statsapi.mlb.com/api/v1/people/{pid}/stats'
LEVELS = {1: 'MLB', 11: 'AAA', 12: 'AA'}  # sportId -> level
SLEEP_S = 1.0


def lookup_id(name_en: str):
    """Chadwick register lookup. Returns None when zero or several candidates match (resolve those by hand)."""
    from pybaseball import playerid_lookup
    parts = name_en.replace('-', ' ').split()
    if len(parts) < 2:
        return None
    hits = playerid_lookup(parts[-1], ' '.join(parts[:-1]), fuzzy=False)
    hits = hits[hits.key_mlbam.notna() & (hits.key_mlbam > 0)]
    return int(hits.key_mlbam.iloc[0]) if len(hits) == 1 else None


def season_lines(pid: int) -> list[dict]:
    rows = []
    for sport_id, level in LEVELS.items():
        r = requests.get(API.format(pid=pid), timeout=30,
                         params={'stats': 'yearByYear', 'group': 'hitting', 'sportId': sport_id})
        r.raise_for_status()
        for block in r.json().get('stats', []):
            for sp in block.get('splits', []):
                s = sp.get('stat', {})
                rows.append({
                    'mlbam_id': pid, 'league': 'MLB' if level == 'MLB' else 'MiLB', 'level': level,
                    'season': int(sp['season']), 'team': sp.get('team', {}).get('name'),
                    'pa': s.get('plateAppearances'), 'ab': s.get('atBats'), 'h': s.get('hits'),
                    'doubles': s.get('doubles'), 'triples': s.get('triples'), 'hr': s.get('homeRuns'),
                    'bb': s.get('baseOnBalls'), 'ibb': s.get('intentionalWalks'), 'hbp': s.get('hitByPitch'),
                    'so': s.get('strikeOuts'), 'sf': s.get('sacFlies'), 'sh': s.get('sacBunts'),
                    'source_url': r.url,
                })
        time.sleep(SLEEP_S)
    return rows


def main(src: str, dst: str):
    players = pd.read_csv(src, dtype={'mlbam_id': 'Int64'})
    out, unresolved = [], []
    for p in players.itertuples():
        pid = p.mlbam_id if pd.notna(p.mlbam_id) else lookup_id(p.player_name_en)
        if pid is None:
            unresolved.append(p.player_name_en)
            continue
        for row in season_lines(int(pid)):
            row['player_name_en'] = p.player_name_en
            out.append(row)
    df = pd.DataFrame(out)
    df['collected_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    # same column order as the template; league averages and park factors are filled in a later step
    cols = pd.read_csv('bridge_season_stats_template.csv', nrows=0).columns
    df.reindex(columns=cols).to_csv(dst, index=False)
    print(f'{len(df)} season lines for {df.mlbam_id.nunique()} players -> {dst}')
    if unresolved:
        print('mlbam_id not resolved (fill by hand):', ', '.join(unresolved))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
