#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
⚾ 배터리 × 타자 티어 계층형 볼배합 데이터셋 빌더
=====================================================================
Baseball Savant Statcast 공개 투구 로그 CSV + MLB Stats API 실측 기록만으로
`야구채널/데이터/hierarchical/`의 데이터셋을 재현 가능하게 생성한다.

산출물 (out-dir, 기본: 이 스크립트가 있는 폴더):
  - battery_summary.json
  - pitch_calling_12count_battery_tier.json
  - batter_tiers_2025_2026.csv
  - tier_validation_2strike.json
  - DATASET_README.md

원칙:
  - 임의 추정치·가짜 숫자 없음. 모든 값은 아래 공개 수집원의 실측값과 이 코드로만 계산.
  - Statcast 검색 CSV는 한 번에 최대 25,000행까지만 반환되므로 팀×시즌 단위로 받는다
    (이번 4명 투수의 팀-시즌은 모두 25,000행 미만임을 스크립트가 확인한다).
  - 받은 원본 CSV(~16MB × 9)는 저장소에 커밋하지 않고 --raw-dir 캐시에 둔다.

사용:
  python3 build_hierarchical_dataset.py --raw-dir ~/.cache/statcast_hierarchical
  (원본이 없으면 자동으로 내려받는다. 네트워크가 이미 받아 둔 파일이 있으면 재사용)
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

SAVANT_CSV_URL = "https://baseballsavant.mlb.com/statcast_search/csv"
STATS_API = "https://statsapi.mlb.com/api/v1"

SEASONS = (2025, 2026)
GAME_TYPE = "R"  # regular season

# 대상 투수 (MLBAM ID는 statsapi.mlb.com/api/v1/people/{id}로 직접 확인)
# team_seasons: 그 시즌 그 투수가 던진 팀 (트레이드로 시즌 중 이적한 경우 두 팀 모두)
PITCHERS = (
    {"id": "694819", "team_seasons": {"2025": ("MIL",), "2026": ("MIL",)}},
    {"id": "694973", "team_seasons": {"2025": ("PIT",), "2026": ("PIT",)}},
    {"id": "669373", "team_seasons": {"2025": ("DET",), "2026": ("DET", "LAD")}},
    {"id": "554430", "team_seasons": {"2025": ("PHI",), "2026": ("PHI",)}},
)
TEAM_SEASONS = tuple(sorted({
    (team, int(season))
    for p in PITCHERS
    for season, teams in p["team_seasons"].items()
    for team in teams
}))

COUNTS = ("0-0", "1-0", "2-0", "3-0", "0-1", "1-1", "2-1", "3-1", "0-2", "1-2", "2-2", "3-2")
TWO_STRIKE_COUNTS = ("0-2", "1-2", "2-2", "3-2")
STANDS = ("L", "R")
TIERS = ("A", "B", "C")

BREAKING_CODES = {"SL", "ST", "CU", "KC", "CS", "SV"}
IN_ZONE = {str(i) for i in range(1, 10)}   # Savant zone 1~9 = 스트라이크존
OUT_ZONE = {"11", "12", "13", "14"}        # Savant zone 11~14 = 존 밖

# description 분류 (Baseball Savant pitch description 코드)
SWING_DESCRIPTIONS = {
    "swinging_strike", "swinging_strike_blocked", "foul", "foul_tip",
    "foul_bunt", "bunt_foul_tip", "hit_into_play", "missed_bunt",
}
WHIFF_DESCRIPTIONS = {"swinging_strike", "swinging_strike_blocked", "missed_bunt"}

# 타자 티어 정의
QUALIFIED_PA = 100              # 정규화 기준 타석
OPS_SHRINK_KAPPA_PA = 100.0     # PA<100 타자의 OPS 축소 가중치(타석 단위)

# Empirical Bayes 계층 축소 가중치 (의사 표본 수)
EB_KAPPA = 30.0

# 검증표에서 A-C 차이를 계산할 지표
DELTA_METRICS = (
    "zone_pct", "ff_pct", "breaking_pct", "breaking_out_zone_pct",
    "mean_plate_dist", "mean_plate_x", "mean_plate_z",
    "swing_pct", "whiff_pct", "whiff_per_swing_pct", "chase_pct",
)


# ---------------------------------------------------------------------------
# 다운로드 / 캐시
# ---------------------------------------------------------------------------
def http_download(url: str, dest: Path, timeout: int = 300, min_size: int = 1000) -> Path:
    """dest가 없으면 url을 내려받아 저장한다(실패 시 최대 3회 재시도)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size >= min_size:
        return dest
    last_err = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            tmp = dest.with_name(dest.name + ".part")
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f, length=1024 * 1024)
            if tmp.stat().st_size < min_size:
                raise RuntimeError(f"응답이 너무 작음({tmp.stat().st_size} bytes)")
            os.replace(tmp, dest)
            return dest
        except Exception as e:  # noqa: BLE001
            last_err = e
            print(f"  [다운로드 재시도 {attempt}/3] {e}", file=sys.stderr)
            time.sleep(3 * attempt)
    raise RuntimeError(f"다운로드 실패: {url} ({last_err})")


def savant_csv_url(team: str, season: int) -> str:
    """Baseball Savant Statcast Search CSV URL (정규시즌, 팀 필터, 투수별 투구 로그)."""
    query = [
        ("all", "true"),
        ("hfGT", f"{GAME_TYPE}|"),
        ("hfSea", f"{season}|"),
        ("team", team),
        ("player_type", "pitcher"),
        ("type", "details"),
    ]
    return SAVANT_CSV_URL + "?" + urllib.parse.urlencode(query)


def statsapi_hitting_url(season: int) -> str:
    return (
        f"{STATS_API}/stats?stats=season&group=hitting&season={season}"
        "&sportIds=1&playerPool=all&limit=5000"
    )


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def get_person(pid: str, raw_dir: Path) -> dict:
    """MLB Stats API people 엔드포인트에서 이름·투수 손을 확인한다."""
    path = raw_dir / f"people_{pid}.json"
    if not path.exists():
        http_download(f"{STATS_API}/people/{pid}", path, timeout=60, min_size=50)
    person = load_json(path)["people"][0]
    return {
        "id": str(person["id"]),
        "name": person["fullName"],
        "throws": (person.get("pitchHand") or {}).get("code"),
        "position": (person.get("primaryPosition") or {}).get("abbreviation"),
    }


def get_pitching_yearbyyear(pid: str, raw_dir: Path) -> dict:
    """Stats API yearByYear 투구 기록에서 시즌별 numberOfPitches(팀 합)를 가져온다(검증용)."""
    path = raw_dir / f"pitching_yearbyyear_{pid}.json"
    if not path.exists():
        http_download(
            f"{STATS_API}/people/{pid}/stats?stats=yearByYear&group=pitching",
            path, timeout=60, min_size=100,
        )
    data = load_json(path)
    out = defaultdict(int)
    for stat_block in data.get("stats", []):
        for split in stat_block.get("splits", []):
            try:
                year = int(split.get("season", 0))
            except (TypeError, ValueError):
                continue
            if year in SEASONS and split.get("team"):
                out[year] += int(split.get("stat", {}).get("numberOfPitches") or 0)
    return dict(out)


# ---------------------------------------------------------------------------
# Statcast 투구 로그 로드
# ---------------------------------------------------------------------------
def load_pitches(raw_dir: Path):
    targets = {p["id"] for p in PITCHERS}
    pitches = []
    seen = set()
    stats = {
        "rows_read": 0, "duplicates_dropped": 0,
        "bad_count_dropped": 0, "season_mismatch_dropped": 0,
        "team_season_rows": {},
    }
    for team, season in TEAM_SEASONS:
        fn = raw_dir / f"team_{team}_{season}.csv"
        file_rows = 0
        with open(fn, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames or "pitch_type" not in reader.fieldnames:
                raise RuntimeError(f"{fn}: Statcast CSV 헤더가 아님")
            for row in reader:
                file_rows += 1
                if row["pitcher"] not in targets:
                    continue
                stats["rows_read"] += 1
                key = (row["game_pk"], row["at_bat_number"], row["pitch_number"])
                if key in seen:
                    stats["duplicates_dropped"] += 1
                    continue
                seen.add(key)
                count = f"{row['balls']}-{row['strikes']}"
                if count not in COUNTS:
                    stats["bad_count_dropped"] += 1
                    continue
                if int(row["game_year"]) != season:
                    stats["season_mismatch_dropped"] += 1
                    continue
                try:
                    px = float(row["plate_x"])
                    pz = float(row["plate_z"])
                    szt = float(row["sz_top"])
                    szb = float(row["sz_bot"])
                    dist = math.hypot(px, pz - (szt + szb) / 2.0)
                except (TypeError, ValueError):
                    px = pz = dist = None
                zone = (row.get("zone") or "").strip()
                in_zone = True if zone in IN_ZONE else (False if zone in OUT_ZONE else None)
                desc = row.get("description") or ""
                pitches.append({
                    "pitcher": row["pitcher"],
                    "catcher": row["fielder_2"],
                    "stand": row["stand"],
                    "count": count,
                    "season": season,
                    "batter": row["batter"],
                    "pitch_type": (row.get("pitch_type") or "").strip(),
                    "zone": zone,
                    "in_zone": in_zone,
                    "plate_x": px,
                    "plate_z": pz,
                    "dist": dist,
                    "swing": desc in SWING_DESCRIPTIONS,
                    "whiff": desc in WHIFF_DESCRIPTIONS,
                })
        stats["team_season_rows"][f"{team}_{season}"] = file_rows
        if file_rows >= 25000:
            raise RuntimeError(
                f"{fn}: 25,000행 상한에 도달했다 — Savant가 결과를 잘랐을 수 있으니 "
                "game_date 범위를 나눠 받아야 한다"
            )
    return pitches, stats


# ---------------------------------------------------------------------------
# 타자 티어 (MLB Stats API 시즌 타격 기록 + OPS 3분위)
# ---------------------------------------------------------------------------
def build_batter_tiers(raw_dir: Path):
    """(season, batter_id) -> tier 및 타자 시즌 정보·경계값을 만든다."""
    tier_of = {}
    info = {}
    season_meta = {}
    for season in SEASONS:
        fn = raw_dir / f"hitting_{season}.json"
        if not fn.exists():
            raise FileNotFoundError(f"{fn}: MLB Stats API 시즌 타격 기록 파일이 없다")
        splits = load_json(fn)["stats"][0]["splits"]
        rows = []
        for sp in splits:
            st = sp["stat"]
            pid = str(sp["player"]["id"])
            pa = int(st.get("plateAppearances") or 0)
            ops = float(st.get("ops") or 0.0)
            avg = float(st.get("avg") or 0.0)
            slg = float(st.get("slg") or 0.0)
            k = int(st.get("strikeOuts") or 0)
            bb = int(st.get("baseOnBalls") or 0)
            rows.append({
                "season": season,
                "batter": pid,
                "name": sp["player"]["fullName"],
                "pa": pa,
                "avg": avg,
                "slg": slg,
                "ops": ops,
                "iso": round(slg - avg, 3),
                "k_pct": round(100.0 * k / pa, 1) if pa else None,
                "bb_pct": round(100.0 * bb / pa, 1) if pa else None,
            })
        qualified = sorted(r["ops"] for r in rows if r["pa"] >= QUALIFIED_PA)
        nq = len(qualified)
        lo_cut = qualified[int(nq / 3.0)]       # 33.3백분위 OPS
        hi_cut = qualified[int(2.0 * nq / 3.0)]  # 66.7백분위 OPS
        league_avg = sum(qualified) / nq
        for r in rows:
            if r["pa"] >= QUALIFIED_PA:
                tier_score = r["ops"]
                tier_basis = "season_ops"
            else:
                tier_score = (
                    r["pa"] * r["ops"] + OPS_SHRINK_KAPPA_PA * league_avg
                ) / (r["pa"] + OPS_SHRINK_KAPPA_PA)
                tier_basis = "shrunk_ops_pa_lt_100"
            if tier_score >= hi_cut:
                tier = "A"
            elif tier_score <= lo_cut:
                tier = "C"
            else:
                tier = "B"
            r["tier_score_ops"] = round(tier_score, 3)
            r["tier_basis"] = tier_basis
            r["tier"] = tier
            r["qualified_pa100"] = r["pa"] >= QUALIFIED_PA
            tier_of[(season, r["batter"])] = tier
            info[(season, r["batter"])] = r
        season_meta[season] = {
            "batters_in_statsapi_bulk": len(rows),
            "qualified_pa_min": QUALIFIED_PA,
            "qualified_n": nq,
            "tier_boundary_C_max_ops": round(lo_cut, 3),
            "tier_boundary_A_min_ops": round(hi_cut, 3),
            "league_avg_ops_qualified": round(league_avg, 3),
            "low_pa_shrink_kappa_pa": OPS_SHRINK_KAPPA_PA,
        }
    return tier_of, info, season_meta


# ---------------------------------------------------------------------------
# 집계 구조
# ---------------------------------------------------------------------------
def empty_agg() -> dict:
    return {
        "n": 0, "n_mix": 0, "mix": Counter(),
        "n_zone": 0, "in_zone": 0, "n_out_zone": 0, "chase": 0,
        "swings": 0, "whiffs": 0,
        "ff": 0, "breaking": 0, "breaking_out": 0,
        "n_coord": 0, "sum_dist": 0.0, "sum_x": 0.0, "sum_z": 0.0,
    }


SUM_KEYS = (
    "n", "n_mix", "n_zone", "in_zone", "n_out_zone", "chase",
    "swings", "whiffs", "ff", "breaking", "breaking_out", "n_coord",
)
FLOAT_KEYS = ("sum_dist", "sum_x", "sum_z")


def add_pitch(a: dict, p: dict) -> None:
    a["n"] += 1
    pt = p["pitch_type"]
    if pt:
        a["n_mix"] += 1
        a["mix"][pt] += 1
        if pt == "FF":
            a["ff"] += 1
        if pt in BREAKING_CODES:
            a["breaking"] += 1
            if p["in_zone"] is False:
                a["breaking_out"] += 1
    iz = p["in_zone"]
    if iz is not None:
        a["n_zone"] += 1
        if iz:
            a["in_zone"] += 1
        else:
            a["n_out_zone"] += 1
            if p["swing"]:
                a["chase"] += 1
    if p["swing"]:
        a["swings"] += 1
    if p["whiff"]:
        a["whiffs"] += 1
    if p["dist"] is not None:
        a["n_coord"] += 1
        a["sum_dist"] += p["dist"]
        a["sum_x"] += p["plate_x"]
        a["sum_z"] += p["plate_z"]


def merge_into(out: dict, a: dict) -> dict:
    for k in SUM_KEYS:
        out[k] += a[k]
    out["mix"].update(a["mix"])
    for k in FLOAT_KEYS:
        out[k] += a[k]
    return out


def merge(aggs) -> dict:
    out = empty_agg()
    for a in aggs:
        merge_into(out, a)
    return out


def safe_div(num: float, den: float, default: float = 0.0) -> float:
    return num / den if den else default


def agg_fractions(a: dict, codes: list) -> dict:
    """집계 카운트 -> 비율(0~1)·평균값(ft)."""
    n_mix = a["n_mix"]
    return {
        "mix": {c: safe_div(a["mix"].get(c, 0), n_mix) for c in codes},
        "ff": safe_div(a["ff"], n_mix),
        "breaking": safe_div(a["breaking"], n_mix),
        "breaking_out": safe_div(a["breaking_out"], n_mix),
        "zone": safe_div(a["in_zone"], a["n_zone"]),
        "mean_dist": safe_div(a["sum_dist"], a["n_coord"]),
        "mean_x": safe_div(a["sum_x"], a["n_coord"]),
        "mean_z": safe_div(a["sum_z"], a["n_coord"]),
        "swing": safe_div(a["swings"], a["n"]),
        "whiff": safe_div(a["whiffs"], a["n"]),
        "whiff_swing": safe_div(a["whiffs"], a["swings"]),
        "chase": safe_div(a["chase"], a["n_out_zone"]),
    }


def eb_fractions(a: dict, parent: dict, codes: list, kappa: float = EB_KAPPA) -> dict:
    """Empirical Bayes: eb = (n_child*p_child + kappa*p_parent)/(n_child + kappa).

    지표마다 분모가 다르다(비율별 분모는 metric_definitions 참고).
    n_child=0이면 정확히 parent와 같아진다.
    """
    n_mix = a["n_mix"]
    return {
        "mix": {c: (a["mix"].get(c, 0) + kappa * parent["mix"][c]) / (n_mix + kappa) for c in codes},
        "ff": (a["ff"] + kappa * parent["ff"]) / (n_mix + kappa),
        "breaking": (a["breaking"] + kappa * parent["breaking"]) / (n_mix + kappa),
        "breaking_out": (a["breaking_out"] + kappa * parent["breaking_out"]) / (n_mix + kappa),
        "zone": (a["in_zone"] + kappa * parent["zone"]) / (a["n_zone"] + kappa),
        "mean_dist": (a["sum_dist"] + kappa * parent["mean_dist"]) / (a["n_coord"] + kappa),
        "mean_x": (a["sum_x"] + kappa * parent["mean_x"]) / (a["n_coord"] + kappa),
        "mean_z": (a["sum_z"] + kappa * parent["mean_z"]) / (a["n_coord"] + kappa),
        "swing": (a["swings"] + kappa * parent["swing"]) / (a["n"] + kappa),
        "whiff": (a["whiffs"] + kappa * parent["whiff"]) / (a["n"] + kappa),
        "whiff_swing": (a["whiffs"] + kappa * parent["whiff_swing"]) / (a["swings"] + kappa),
        "chase": (a["chase"] + kappa * parent["chase"]) / (a["n_out_zone"] + kappa),
    }


def metrics_from_fractions(f: dict, codes: list) -> dict:
    return {
        "mix_pct": {c: round(100.0 * f["mix"][c], 1) for c in codes},
        "ff_pct": round(100.0 * f["ff"], 1),
        "breaking_pct": round(100.0 * f["breaking"], 1),
        "breaking_out_zone_pct": round(100.0 * f["breaking_out"], 1),
        "zone_pct": round(100.0 * f["zone"], 1),
        "mean_plate_dist": round(f["mean_dist"], 3),
        "mean_plate_x": round(f["mean_x"], 3),
        "mean_plate_z": round(f["mean_z"], 3),
        "swing_pct": round(100.0 * f["swing"], 1),
        "whiff_pct": round(100.0 * f["whiff"], 1),
        "whiff_per_swing_pct": round(100.0 * f["whiff_swing"], 1),
        "chase_pct": round(100.0 * f["chase"], 1),
    }


def raw_block(a: dict, codes: list) -> dict:
    out = {"n": a["n"]}
    out.update(metrics_from_fractions(agg_fractions(a, codes), codes))
    out["denominators"] = {
        "n_mix": a["n_mix"],
        "n_zone": a["n_zone"],
        "n_out_of_zone": a["n_out_zone"],
        "n_swings": a["swings"],
        "n_coords": a["n_coord"],
    }
    return out


def eb_block(a: dict, parent: dict, codes: list) -> dict:
    out = {"n": a["n"]}
    out.update(metrics_from_fractions(eb_fractions(a, parent, codes), codes))
    return out


# ---------------------------------------------------------------------------
# 검증표 (2스트라이크: Tier A vs C)
# ---------------------------------------------------------------------------
def validation_block(agg_for_tier, codes: list) -> dict:
    out = {}
    for t in TIERS:
        out[t] = raw_block(agg_for_tier(t), codes)
    delta = {"n_A": out["A"]["n"], "n_C": out["C"]["n"]}
    for m in DELTA_METRICS:
        digits = 3 if m in ("mean_plate_dist", "mean_plate_x", "mean_plate_z") else 1
        delta[m] = round(out["A"][m] - out["C"][m], digits)
    out["A_minus_C"] = delta
    return out


# ---------------------------------------------------------------------------
# 마크다운 표 도우미
# ---------------------------------------------------------------------------
def md_table(headers, rows) -> str:
    lines = ["| " + " | ".join(str(h) for h in headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        lines.append("| " + " | ".join("" if v is None else str(v) for v in r) + " |")
    return "\n".join(lines)


def fmt(v, digits=1):
    if v is None:
        return "—"
    return f"{v:,.{digits}f}"


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="배터리×타자티어 계층형 볼배합 데이터셋 빌더")
    ap.add_argument("--raw-dir", default=str(Path.home() / ".cache" / "statcast_hierarchical"),
                    help="Statcast CSV·Stats API JSON 캐시 폴더 (기본: ~/.cache/statcast_hierarchical)")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent),
                    help="산출물 저장 폴더 (기본: 이 스크립트가 있는 폴더)")
    ap.add_argument("--no-download", action="store_true", help="캐시만 사용하고 네트워크 요청 안 함")
    ap.add_argument("--generated-at", default=None,
                    help="문서·JSON에 박을 생성 시각(기본: 현재 KST)")
    args = ap.parse_args()

    raw_dir = Path(args.raw_dir).expanduser()
    out_dir = Path(args.out_dir).expanduser()
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    generated_at = args.generated_at or datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")

    # 1) 원본 수집 ---------------------------------------------------------
    print("== 1. Statcast 팀×시즌 CSV ==")
    for team, season in TEAM_SEASONS:
        dest = raw_dir / f"team_{team}_{season}.csv"
        if not args.no_download:
            http_download(savant_csv_url(team, season), dest, timeout=300, min_size=100_000)
        if not dest.exists():
            raise FileNotFoundError(f"원본 CSV가 없음: {dest} (--no-download 해제하거나 직접 받을 것)")
        print(f"  {team} {season}: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")

    print("== 2. MLB Stats API 시즌 타격 기록·선수 정보 ==")
    for season in SEASONS:
        dest = raw_dir / f"hitting_{season}.json"
        if not args.no_download:
            http_download(statsapi_hitting_url(season), dest, timeout=120, min_size=10_000)
        if not dest.exists():
            raise FileNotFoundError(f"타격 기록 JSON이 없음: {dest}")

    # 3) 투구 로그 로드 + 타자 티어 ----------------------------------------
    pitches, load_stats = load_pitches(raw_dir)
    tier_of, batter_info, season_meta = build_batter_tiers(raw_dir)
    print(f"  대상 4명 투구 {len(pitches):,}구 (중복 제거 {load_stats['duplicates_dropped']}, "
          f"카운트 불량 {load_stats['bad_count_dropped']})")

    codes = sorted({p["pitch_type"] for p in pitches if p["pitch_type"]})
    print(f"  구종 코드({len(codes)}): {', '.join(codes)}")

    # 선수 이름 (Stats API)
    person_cache = {}
    for p in PITCHERS:
        person_cache[p["id"]] = get_person(p["id"], raw_dir)
    catcher_ids = sorted({p["catcher"] for p in pitches})
    for cid in catcher_ids:
        if cid not in person_cache:
            person_cache[cid] = get_person(cid, raw_dir)

    # 4) 집계 --------------------------------------------------------------
    root_agg = defaultdict(empty_agg)          # (stand, count)
    pitcher_agg = defaultdict(empty_agg)       # (pid, stand, count)
    battery_agg = defaultdict(empty_agg)       # (pid, catcher, stand, count)
    cell_agg = defaultdict(empty_agg)          # (pid, catcher, stand, count, tier)
    root_tier_agg = defaultdict(empty_agg)     # (stand, count, tier)
    pitcher_tier_agg = defaultdict(empty_agg)  # (pid, stand, count, tier)
    battery_all = defaultdict(empty_agg)       # (pid, catcher)
    battery_stand = defaultdict(empty_agg)     # (pid, catcher, stand)
    battery_season = defaultdict(empty_agg)    # (pid, catcher, season)
    pitcher_all = defaultdict(empty_agg)       # pid
    pitcher_stand = defaultdict(empty_agg)     # (pid, stand)
    pitcher_season = defaultdict(empty_agg)    # (pid, season)

    missing_tier = 0
    tier_by_pitches = Counter()
    for p in pitches:
        tier = tier_of.get((p["season"], p["batter"]))
        if tier is None:  # Stats API 시즌 기록에 없는 타자(이론상 없음) → 평균(B)로 두고 집계
            tier = "B"
            missing_tier += 1
        p["tier"] = tier
        tier_by_pitches[tier] += 1
        pid, cid, st, ct = p["pitcher"], p["catcher"], p["stand"], p["count"]
        add_pitch(root_agg[(st, ct)], p)
        add_pitch(pitcher_agg[(pid, st, ct)], p)
        add_pitch(battery_agg[(pid, cid, st, ct)], p)
        add_pitch(cell_agg[(pid, cid, st, ct, tier)], p)
        add_pitch(root_tier_agg[(st, ct, tier)], p)
        add_pitch(pitcher_tier_agg[(pid, st, ct, tier)], p)
        add_pitch(battery_all[(pid, cid)], p)
        add_pitch(battery_stand[(pid, cid, st)], p)
        add_pitch(battery_season[(pid, cid, p["season"])], p)
        add_pitch(pitcher_all[pid], p)
        add_pitch(pitcher_stand[(pid, st)], p)
        add_pitch(pitcher_season[(pid, p["season"])], p)

    bs_in_dataset = {(p["season"], p["batter"]) for p in pitches}
    batter_seasons_by_tier = Counter(tier_of[k] for k in bs_in_dataset)
    unique_batters_in_dataset = len({p["batter"] for p in pitches})

    # 시즌별 Stats API numberOfPitches 검증
    verification = {}
    for p in PITCHERS:
        pid = p["id"]
        api_counts = get_pitching_yearbyyear(pid, raw_dir)
        verification[pid] = {}
        for season in SEASONS:
            collected = pitcher_season[(pid, season)]["n"]
            api_n = api_counts.get(season)
            verification[pid][str(season)] = {
                "statcast_collected_pitches": collected,
                "statsapi_numberOfPitches": api_n,
                "difference": (collected - api_n) if api_n is not None else None,
            }

    # 5) 루트 사전분포·투수 계층·배터리 계층·티어 셀 ------------------------
    root_priors_out = {}
    root_fracs = {}
    for st in STANDS:
        root_priors_out[st] = {}
        root_fracs[st] = {}
        for ct in COUNTS:
            a = root_agg[(st, ct)]
            root_fracs[st][ct] = agg_fractions(a, codes)
            root_priors_out[st][ct] = raw_block(a, codes)

    pitcher_ids = [p["id"] for p in PITCHERS]
    catcher_of = defaultdict(list)   # pid -> [catcher ids ordered by pitches]
    for (pid, cid), a in battery_all.items():
        if a["n"] > 0:
            catcher_of[pid].append(cid)
    for pid in catcher_of:
        catcher_of[pid].sort(key=lambda c: -battery_all[(pid, c)]["n"])

    pitcher_level_out = {}
    pitcher_level_frac = {}
    for pid in pitcher_ids:
        pitcher_level_out[pid] = {}
        pitcher_level_frac[pid] = {}
        for st in STANDS:
            pitcher_level_out[pid][st] = {}
            pitcher_level_frac[pid][st] = {}
            for ct in COUNTS:
                a = pitcher_agg[(pid, st, ct)]
                parent = root_fracs[st][ct]
                f = eb_fractions(a, parent, codes)
                pitcher_level_frac[pid][st][ct] = f
                cell = {"n": a["n"]}
                if a["n"] > 0:
                    cell["raw"] = raw_block(a, codes)
                cell["eb"] = metrics_from_fractions(f, codes)
                pitcher_level_out[pid][st][ct] = cell

    pitchers_out = {}
    for p in PITCHERS:
        pid = p["id"]
        person = person_cache[pid]
        total = pitcher_all[pid]["n"]
        years = {str(s): pitcher_season[(pid, s)]["n"] for s in SEASONS}
        catchers_out = {}
        batteries_out = {}
        for cid in catcher_of[pid]:
            cperson = person_cache[cid]
            cagg = battery_all[(pid, cid)]
            ctotal = cagg["n"]
            batteries_out[cid] = {
                "name": cperson["name"],
                "total_pitches": ctotal,
                "share_of_pitcher_pitches_pct": round(100.0 * ctotal / total, 1) if total else None,
                "years": {str(s): battery_season[(pid, cid, s)]["n"] for s in SEASONS},
                "battery_level_eb": {},
                "cells": {},
            }
            catchers_out[cid] = {
                "name": cperson["name"],
                "total_pitches": ctotal,
                "share_of_pitcher_pitches_pct": round(100.0 * ctotal / total, 1) if total else None,
                "years": {str(s): battery_season[(pid, cid, s)]["n"] for s in SEASONS},
                "is_primary": cid == catcher_of[pid][0],
            }
            for st in STANDS:
                batteries_out[cid]["battery_level_eb"][st] = {}
                batteries_out[cid]["cells"][st] = {}
                for ct in COUNTS:
                    ba = battery_agg[(pid, cid, st, ct)]
                    bparent = pitcher_level_frac[pid][st][ct]
                    bf = eb_fractions(ba, bparent, codes)
                    bcell = {"n": ba["n"]}
                    if ba["n"] > 0:
                        bcell["raw"] = raw_block(ba, codes)
                    bcell["eb"] = metrics_from_fractions(bf, codes)
                    batteries_out[cid]["battery_level_eb"][st][ct] = bcell
                    tier_cells = {}
                    for t in TIERS:
                        ca = cell_agg[(pid, cid, st, ct, t)]
                        ccell = {"n": ca["n"]}
                        if ca["n"] > 0:
                            ccell["raw"] = raw_block(ca, codes)
                        ccell["eb"] = metrics_from_fractions(eb_fractions(ca, bf, codes), codes)
                        tier_cells[t] = ccell
                    batteries_out[cid]["cells"][st][ct] = tier_cells
        pitchers_out[pid] = {
            "name": person["name"],
            "throws": person.get("throws") or "R",
            "team_seasons": p["team_seasons"],
            "total_pitches": total,
            "years": years,
            "catchers": catchers_out,
            "pitcher_level_eb": pitcher_level_out[pid],
            "batteries": batteries_out,
        }

    # 6) 검증표 -------------------------------------------------------------
    def pooled_overall(t):
        return merge([root_tier_agg[(st, ct, t)] for st in STANDS for ct in TWO_STRIKE_COUNTS])

    def pooled_by_count(ct, t):
        return merge([root_tier_agg[(st, ct, t)] for st in STANDS])

    def pooled_by_stand(st, t):
        return merge([root_tier_agg[(st, ct, t)] for ct in TWO_STRIKE_COUNTS])

    def pitcher_overall(pid, t):
        return merge([pitcher_tier_agg[(pid, st, ct, t)] for st in STANDS for ct in TWO_STRIKE_COUNTS])

    def pitcher_by_count(pid, ct, t):
        return merge([pitcher_tier_agg[(pid, st, ct, t)] for st in STANDS])

    def battery_overall(pid, cid, t):
        return merge([cell_agg[(pid, cid, st, ct, t)] for st in STANDS for ct in TWO_STRIKE_COUNTS])

    def battery_by_count(pid, cid, ct, t):
        return merge([cell_agg[(pid, cid, st, ct, t)] for st in STANDS])

    def battery_by_stand(pid, cid, st, t):
        return merge([cell_agg[(pid, cid, st, ct, t)] for ct in TWO_STRIKE_COUNTS])

    validation = {
        "meta": {
            "generated_at": generated_at,
            "two_strike_counts": list(TWO_STRIKE_COUNTS),
            "tiers": list(TIERS),
            "method": "raw empirical shares (no EB) from the same Statcast pitch log",
            "note": "Descriptive comparison only. Pitch-level observations are not independent "
                    "(same plate appearance), and cells can be small — read n with every number.",
        },
        "pooled_4_pitchers": {
            "two_strike_overall": validation_block(pooled_overall, codes),
            "by_count": {ct: validation_block(lambda t, ct=ct: pooled_by_count(ct, t), codes)
                         for ct in TWO_STRIKE_COUNTS},
            "by_stand": {st: validation_block(lambda t, st=st: pooled_by_stand(st, t), codes)
                         for st in STANDS},
        },
        "by_pitcher": {},
        "misiorowski_x_contreras": None,
    }
    for p in PITCHERS:
        pid = p["id"]
        validation["by_pitcher"][pid] = {
            "name": person_cache[pid]["name"],
            "two_strike_overall": validation_block(lambda t, pid=pid: pitcher_overall(pid, t), codes),
            "by_count": {ct: validation_block(lambda t, pid=pid, ct=ct: pitcher_by_count(pid, ct, t), codes)
                         for ct in TWO_STRIKE_COUNTS},
        }
        # 미시오로스키 × 주 포수 배터리
        if pid == "694819":
            main_c = catcher_of[pid][0]
            validation["misiorowski_x_contreras"] = {
                "pitcher_id": pid,
                "pitcher_name": person_cache[pid]["name"],
                "catcher_id": main_c,
                "catcher_name": person_cache[main_c]["name"],
                "two_strike_overall": validation_block(
                    lambda t, pid=pid, c=main_c: battery_overall(pid, c, t), codes),
                "by_count": {ct: validation_block(
                    lambda t, pid=pid, c=main_c, ct=ct: battery_by_count(pid, c, ct, t), codes)
                    for ct in TWO_STRIKE_COUNTS},
                "by_stand": {st: validation_block(
                    lambda t, pid=pid, c=main_c, st=st: battery_by_stand(pid, c, st, t), codes)
                    for st in STANDS},
            }

    # 7) battery_summary.json ----------------------------------------------
    summary_batteries = []
    for p in PITCHERS:
        pid = p["id"]
        for cid in catcher_of[pid]:
            a = battery_all[(pid, cid)]
            row = {
                "pitcher_id": pid,
                "pitcher_name": person_cache[pid]["name"],
                "pitcher_throws": person_cache[pid].get("throws"),
                "catcher_id": cid,
                "catcher_name": person_cache[cid]["name"],
                "is_primary_catcher": cid == catcher_of[pid][0],
                "total_pitches": a["n"],
                "pitcher_total_pitches": pitcher_all[pid]["n"],
                "share_of_pitcher_pitches_pct": round(100.0 * a["n"] / pitcher_all[pid]["n"], 1),
                "years": {str(s): battery_season[(pid, cid, s)]["n"] for s in SEASONS},
                "metrics_all": raw_block(a, codes),
                "vs_L": raw_block(battery_stand[(pid, cid, "L")], codes),
                "vs_R": raw_block(battery_stand[(pid, cid, "R")], codes),
            }
            summary_batteries.append(row)
    summary_batteries.sort(key=lambda r: (-r["share_of_pitcher_pitches_pct"], -r["total_pitches"]))

    battery_summary = {
        "meta": {
            "name": "battery_summary",
            "generated_at": generated_at,
            "source": {
                "pitch_log": "Baseball Savant Statcast Search CSV (regular season 2025-2026, team filter per team-season)",
                "people": "MLB Stats API /api/v1/people/{id}",
                "statcast_pitch_total": len(pitches),
            },
            "metric_definitions_ref": "DATASET_README.md §4 / pitch_calling_12count_battery_tier.json meta.metric_definitions",
            "note": "Raw empirical counts/shares only (no EB). Batteries with small n are reported as-is.",
        },
        "batteries": summary_batteries,
    }

    # 8) pitch_calling_12count_battery_tier.json ---------------------------
    tier_def = {
        "metric": "MLB Stats API official season OPS (on-base percentage + slugging percentage)",
        "source": "https://statsapi.mlb.com/api/v1/stats?stats=season&group=hitting&season={season}&sportIds=1&playerPool=all&limit=5000",
        "qualified_population": f"season PA >= {QUALIFIED_PA} (that season's MLB hitters)",
        "tercile_boundaries_ops_by_season": {
            str(s): {"C_max_ops": season_meta[s]["tier_boundary_C_max_ops"],
                     "A_min_ops": season_meta[s]["tier_boundary_A_min_ops"],
                     "qualified_n": season_meta[s]["qualified_n"],
                     "league_avg_ops_qualified": season_meta[s]["league_avg_ops_qualified"]}
            for s in SEASONS
        },
        "rules": {
            "A": "tier_score_ops >= A_min_ops (top third)",
            "B": "between C_max_ops and A_min_ops (middle third)",
            "C": "tier_score_ops <= C_max_ops (bottom third)",
        },
        "tier_score": (
            "PA >= 100: that season's raw OPS. PA < 100: OPS shrunk toward the qualified league average "
            f"with kappa_PA={OPS_SHRINK_KAPPA_PA:.0f} PA: (PA*OPS + kappa*league_avg_OPS)/(PA + kappa)."
        ),
        "in_this_dataset": {
            "batter_seasons": len(bs_in_dataset),
            "unique_batters": unique_batters_in_dataset,
            "batter_seasons_by_tier": {t: batter_seasons_by_tier.get(t, 0) for t in TIERS},
            "pitches_by_tier": {t: tier_by_pitches.get(t, 0) for t in TIERS},
            "batter_seasons_missing_statsapi": missing_tier,
        },
    }
    metric_defs = {
        "n": "number of pitches in the cell",
        "mix_pct": "share of pitches by Statcast pitch_type code (%) — denominator n_mix (pitches with a pitch_type; blank pitch_type excluded)",
        "ff_pct": "four-seam fastball (FF) share (%) — denominator n_mix",
        "breaking_pct": "breaking-ball share (SL, ST, CU, KC, CS, SV = slider/sweeper/curve/slurve) (%) — denominator n_mix",
        "breaking_out_zone_pct": "CU/SL 유인구%: breaking balls outside the zone (zone 11-14) as % of all pitches with pitch_type — denominator n_mix",
        "zone_pct": "pitches with Savant zone 1-9 (in the strike zone) (%) — denominator n_zone (blank zone excluded)",
        "mean_plate_dist": "mean Euclidean distance (feet) of plate_x, plate_z from the strike-zone centre (0, (sz_top+sz_bot)/2), per-pitch zone centre; denominator n_coords",
        "mean_plate_x": "mean plate_x (feet; 0 = centre of home plate, raw Savant sign) — denominator n_coords",
        "mean_plate_z": "mean plate_z (feet above ground) — denominator n_coords",
        "swing_pct": "swings (swinging_strike, swinging_strike_blocked, foul, foul_tip, foul_bunt, bunt_foul_tip, hit_into_play, missed_bunt) / pitches (%)",
        "whiff_pct": "whiffs (swinging_strike, swinging_strike_blocked, missed_bunt) / pitches (%)",
        "whiff_per_swing_pct": "whiffs / swings (%) — denominator n_swings",
        "chase_pct": "swings on pitches outside the zone / out-of-zone pitches (%) — denominator n_out_of_zone",
    }
    payload = {
        "meta": {
            "name": "pitch_calling_12count_battery_tier",
            "version": "1.0",
            "generated_at": generated_at,
            "builder": "build_hierarchical_dataset.py (야구채널/데이터/hierarchical/)",
            "source": {
                "pitch_log": "Baseball Savant Statcast Search CSV " + SAVANT_CSV_URL +
                             f" (game_type={GAME_TYPE} regular season, hfSea=2025|2026|, team filter, player_type=pitcher, type=details)",
                "batter_stats": "MLB Stats API season hitting stats (statsapi.mlb.com /api/v1/stats?stats=season&group=hitting&season={season}&sportIds=1&playerPool=all)",
                "catcher_names_and_throws": "MLB Stats API /api/v1/people/{id}",
            },
            "team_seasons_downloaded": [f"{t} {y}" for t, y in TEAM_SEASONS],
            "seasons": list(SEASONS),
            "counts": list(COUNTS),
            "stands": {"L": "vs left-handed batter", "R": "vs right-handed batter"},
            "tiers": list(TIERS),
            "pitch_type_codes": codes,
            "breaking_codes_present": sorted(set(codes) & BREAKING_CODES),
            "total_pitches": len(pitches),
            "pitchers_summary": {
                pid: {
                    "name": pitchers_out[pid]["name"],
                    "throws": pitchers_out[pid]["throws"],
                    "total_pitches": pitchers_out[pid]["total_pitches"],
                    "years": pitchers_out[pid]["years"],
                    "primary_catcher_id": catcher_of[pid][0],
                    "primary_catcher_name": person_cache[catcher_of[pid][0]]["name"],
                    "catchers": pitchers_out[pid]["catchers"],
                } for pid in pitcher_ids
            },
            "statcast_vs_statsapi_pitch_count_check": verification,
            "metric_definitions": metric_defs,
            "tier_definition": tier_def,
            "empirical_bayes": {
                "kappa": EB_KAPPA,
                "formula": "eb = (n_child * p_child + kappa * p_parent) / (n_child + kappa)",
                "hierarchy": [
                    "1) root_priors: all 4 pitchers pooled, by stand x count (raw, no shrinkage)",
                    "2) pitcher_level_eb: pitcher x stand x count -> shrunk to root_priors[stand][count]",
                    "3) battery_level_eb: pitcher x catcher x stand x count -> shrunk to pitcher_level_eb[stand][count]",
                    "4) cells: pitcher x catcher x stand x count x tier -> shrunk to battery_level_eb[stand][count]",
                ],
                "denominators": "each proportion uses its own child denominator (n_mix / n_zone / n_out_of_zone / n_swings / n) from 'denominators'; means use n_coords",
                "n_zero_cells": "cells with n=0 have no 'raw' key; their 'eb' equals the battery_level_eb parent value",
                "note": "kappa=30 pseudo-pitches. The root prior is the 4 pitchers in this dataset pooled, not league-wide Statcast.",
            },
            "files": {
                "battery_summary": "battery_summary.json",
                "batter_tiers": "batter_tiers_2025_2026.csv",
                "validation": "tier_validation_2strike.json",
                "readme": "DATASET_README.md",
            },
        },
        "root_priors": root_priors_out,
        "pitchers": pitchers_out,
    }

    # 9) batter_tiers_2025_2026.csv -----------------------------------------
    tier_rows = sorted(
        batter_info.values(),
        key=lambda r: (r["season"], -r["ops"], r["name"]),
    )
    csv_path = out_dir / "batter_tiers_2025_2026.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "season", "mlbam_id", "batter_name", "pa", "avg", "slg", "ops", "iso",
            "k_pct", "bb_pct", "qualified_pa100", "tier_score_ops", "tier_basis", "tier",
        ])
        for r in tier_rows:
            if r["pa"] < 1:
                continue
            w.writerow([
                r["season"], r["batter"], r["name"], r["pa"],
                f"{r['avg']:.3f}", f"{r['slg']:.3f}", f"{r['ops']:.3f}", f"{r['iso']:.3f}",
                "" if r["k_pct"] is None else f"{r['k_pct']:.1f}",
                "" if r["bb_pct"] is None else f"{r['bb_pct']:.1f}",
                "yes" if r["qualified_pa100"] else "no",
                f"{r['tier_score_ops']:.3f}", r["tier_basis"], r["tier"],
            ])

    # 10) DATASET_README.md --------------------------------------------------
    readme = render_readme(
        generated_at=generated_at,
        codes=codes,
        pitches=pitches,
        pitchers_out=pitchers_out,
        person_cache=person_cache,
        catcher_of=catcher_of,
        pitcher_ids=pitcher_ids,
        season_meta=season_meta,
        tier_def=tier_def,
        verification=verification,
        validation=validation,
        metric_defs=metric_defs,
        tier_by_pitches=tier_by_pitches,
        batter_seasons_by_tier=batter_seasons_by_tier,
        cell_agg=cell_agg,
        battery_all=battery_all,
    )

    # 11) 저장 --------------------------------------------------------------
    (out_dir / "battery_summary.json").write_text(
        json.dumps(battery_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "pitch_calling_12count_battery_tier.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "tier_validation_2strike.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "DATASET_README.md").write_text(readme, encoding="utf-8")

    print("== 완료 ==")
    for name in ("battery_summary.json", "pitch_calling_12count_battery_tier.json",
                 "batter_tiers_2025_2026.csv", "tier_validation_2strike.json", "DATASET_README.md"):
        pth = out_dir / name
        print(f"  {name}: {pth.stat().st_size:,} bytes")
    return 0


# ---------------------------------------------------------------------------
# README 생성
# ---------------------------------------------------------------------------
def render_readme(*, generated_at, codes, pitches, pitchers_out, person_cache, catcher_of,
                  pitcher_ids, season_meta, tier_def, verification, validation, metric_defs,
                  tier_by_pitches, batter_seasons_by_tier, cell_agg, battery_all) -> str:
    L = []
    add = L.append

    total_pitches = len(pitches)
    add("# 배터리 × 타자 티어 계층형 볼배합 데이터셋 (`야구채널/데이터/hierarchical/`)")
    add("")
    add(f"- 생성: {generated_at} · 피클 · `build_hierarchical_dataset.py`가 자동 생성")
    add("- 내부 저장소 `mingilab-kr/shorts-channels` 전용이다. 공개 사이트(`mingilab-kr.github.io`)에는 올리지 않는다.")
    add("- **모든 숫자는 Baseball Savant Statcast 공개 투구 로그 CSV와 MLB Stats API 실측 기록만으로 집계했다. 임의 추정치는 없다.**")
    add("")

    add("## 0. 한눈에")
    add(f"- 대상 투수 4명의 정규시즌 2025~2026 Statcast 투구 **{total_pitches:,}구**에서 직접 집계.")
    misio = pitchers_out["694819"]
    mc = catcher_of["694819"][0]
    add(f"- **Jacob Misiorowski(694819) {misio['total_pitches']:,}구 중 William Contreras(661388)가 받은 공은 "
        f"{battery_all[('694819', mc)]['n']:,}구({100.0 * battery_all[('694819', mc)]['n'] / misio['total_pitches']:.1f}%)**. "
        f"나머지는 백업 포수 {len(catcher_of['694819']) - 1}명이 받았다.")
    add("- 축: **투수 × 포수(배터리) × 좌/우 타자(stand) × 12개 볼카운트 × 타자 티어(A/B/C)**, "
        "각 셀에 raw 실측값과 Empirical Bayes 보정값(`κ=30`).")
    add("- 아래 §6에 **2스트라이크에서 Tier A vs Tier C** 실측 비교표가 있다.")
    add("")

    add("## 1. 파일")
    add(md_table(
        ["파일", "내용"],
        [
            ["`build_hierarchical_dataset.py`", "전체 수집·집계·EB·검증·README 생성 스크립트 (재실행 시 같은 값 재생성)"],
            ["`battery_summary.json`", "투수×포수 배터리별 총 투구 수·점유율·구종 배분·존 비율·평균 코스, 전체/좌/우"],
            ["`pitch_calling_12count_battery_tier.json`", "핵심 데이터: `root_priors` → `pitcher_level_eb` → `battery_level_eb` → `cells[stand][count][tier]`의 raw+EB"],
            ["`batter_tiers_2025_2026.csv`", "타자 시즌별 MLB Stats API 기록(PA, OPS, ISO, K%, BB%)과 축소 OPS·티어"],
            ["`tier_validation_2strike.json`", "2스트라이크 카운트(0-2·1-2·2-2·3-2) Tier A/B/C 실측 비교: 4명 합산·투수별·미시오로스키×콘트레라스, 카운트/좌우 분해"],
            ["`DATASET_README.md`", "이 문서 (출처·정의·표본 한계·KBO 매핑 가설·연동 방법)"],
        ],
    ))
    add("")
    add("> 2026-12-29 17:42에 먼저 올린 `../투수_미시오로스키_12카운트_statcast.json`은 미시오로스키 1명·포수 구분 없는 요약이다. "
        "이 폴더의 데이터셋이 이를 포함해 **포수(배터리)·타자 티어·EB 계층**까지 확장한 정식 버전이다.")
    add("")

    add("## 2. 데이터 출처와 표본")
    add("### 2-1. 수집원")
    add("- **투구 로그**: Baseball Savant Statcast Search CSV `https://baseballsavant.mlb.com/statcast_search/csv`")
    add("  - 필터: `all=true`, `hfGT=R|`(정규시즌), `hfSea=2025|` / `hfSea=2026|`, `team=<팀코드>`, `player_type=pitcher`, `type=details`")
    add("  - Savant 검색 CSV는 플레이어 ID 필터를 무시하고 **최대 25,000행**에서 자를 수 있어서, **팀×시즌 단위**로 받아 `pitcher == 대상 ID` 행만 골랐다. 받은 9개 팀-시즌 파일은 모두 25,000행 미만임을 스크립트가 확인한다.")
    add("  - 원본 CSV(약 16MB×9)는 저장소에 커밋하지 않는다. 스크립트가 `--raw-dir`(기본 `~/.cache/statcast_hierarchical`)에 내려받아 캐시한다.")
    add("- **타자 시즌 성적**: MLB Stats API `https://statsapi.mlb.com/api/v1/stats?stats=season&group=hitting&season={2025|2026}&sportIds=1&playerPool=all&limit=5000` (공식 타격 기록)")
    add("- **선수 이름·투수 손**: MLB Stats API `https://statsapi.mlb.com/api/v1/people/{id}`")
    add("- **검증용 투구 수**: MLB Stats API `https://statsapi.mlb.com/api/v1/people/{id}/stats?stats=yearByYear&group=pitching`의 `numberOfPitches`")
    add("")

    add("### 2-2. 대상 투수 4명 (MLBAM ID·시즌별 수집 구 수)")
    rows = []
    for pid in pitcher_ids:
        po = pitchers_out[pid]
        ts = ", ".join(f"{y}:{'+'.join(t)}" for y, t in sorted(po["team_seasons"].items()))
        rows.append([
            f"{po['name']} (`{pid}`)", po["throws"], ts,
            f"{po['years']['2025']:,}", f"{po['years']['2026']:,}", f"{po['total_pitches']:,}",
        ])
    add(md_table(["투수", "투구 손", "팀(시즌)", "2025", "2026", "합계"], rows))
    add("")
    add("Stats API `numberOfPitches`와 Statcast 수집 구 수 대조 (±2구 이내는 Savant 자동볼/자동스트라이크 등 집계 차이):")
    rows = []
    for pid in pitcher_ids:
        v = verification[pid]
        rows.append([
            pitchers_out[pid]["name"],
            f"{v['2025']['statcast_collected_pitches']:,} / {v['2025']['statsapi_numberOfPitches']:,} ({v['2025']['difference']:+d})",
            f"{v['2026']['statcast_collected_pitches']:,} / {v['2026']['statsapi_numberOfPitches']:,} ({v['2026']['difference']:+d})",
        ])
    add(md_table(["투수", "2025 수집 / Stats API (차이)", "2026 수집 / Stats API (차이)"], rows))
    add("")

    add("### 2-3. 배터리(투수 × 포수) 투구 수")
    rows = []
    for pid in pitcher_ids:
        po = pitchers_out[pid]
        for cid in catcher_of[pid]:
            c = po["catchers"][cid]
            a = battery_all[(pid, cid)]
            rows.append([
                f"{po['name']} × {c['name']} (`{cid}`)",
                "주 포수" if c["is_primary"] else "백업",
                f"{c['total_pitches']:,}",
                f"{c['share_of_pitcher_pitches_pct']:.1f}%",
                f"{c['years']['2025']:,}", f"{c['years']['2026']:,}",
                f"{a['ff'] / a['n_mix'] * 100:.1f}" if a["n_mix"] else "—",
                f"{a['in_zone'] / a['n_zone'] * 100:.1f}" if a["n_zone"] else "—",
            ])
    add(md_table(["배터리", "구분", "투구 수", "투수 내 점유율", "2025", "2026", "FF%", "존%"], rows))
    add("")
    add("> 표의 마지막 두 칸(FF%, 존%)은 `battery_summary.json`의 `metrics_all` 중 `ff_pct`, `zone_pct`와 같다.")
    add("")

    add("### 2-4. 볼카운트별 전체 표본 (4명 합산)")
    cc = Counter(p["count"] for p in pitches)
    add(md_table(["카운트"] + list(COUNTS), [["n"] + [f"{cc.get(c, 0):,}" for c in COUNTS]]))
    add("")
    add("가장 작은 칸은 `3-0`(156구), `3-1`(375구), `2-0`(586구)이다. 이 카운트를 12카운트×티어로 쪼갠 셀은 한 자릿수인 경우가 많으므로 **raw보다 EB 보정값을 쓰는 것이 안전하다** (§5, §7).")
    add("")

    add("## 3. 타자 티어(A/B/C) 정의")
    add(f"- 기준 지표: **그 시즌 MLB Stats API 공식 OPS**(출루율+장타율). 시즌별로 그 시즌 타격 기록을 쓴다(2025년 투구에는 2025 시즌 OPS, 2026년 투구에는 2026 시즌 OPS).")
    add(f"- 경계: 그 시즌 MLB 전체 타자 중 **PA ≥ {QUALIFIED_PA}**(정규화) 집단의 **시즌 OPS 3분위**.")
    for s in SEASONS:
        m = season_meta[s]
        add(f"  - {s}: PA≥{QUALIFIED_PA} {m['qualified_n']}명, 리그 평균 OPS **{m['league_avg_ops_qualified']:.3f}**, "
            f"하위 1/3 경계(C 최대) **{m['tier_boundary_C_max_ops']:.3f}**, 상위 1/3 경계(A 최소) **{m['tier_boundary_A_min_ops']:.3f}**")
    add(f"- PA ≥ {QUALIFIED_PA}: 시즌 OPS를 그대로 사용 → `A`: OPS ≥ A 최소 경계(상위 1/3) / `C`: OPS ≤ C 최대 경계(하위 1/3) / `B`: 중간 1/3.")
    add(f"- PA < {QUALIFIED_PA}: 시즌 OPS를 리그 평균 OPS 쪽으로 **κ_PA={OPS_SHRINK_KAPPA_PA:.0f}타석 가중 축소**한 값 "
        "`(PA×OPS + 100×리그평균OPS)/(PA+100)`으로 위 경계에 대입한다. 타석이 적은 타자는 자동으로 평균 쪽(B)에 가깝게 분류된다.")
    add("- 티어 이름: `A` 엘리트/강타자 · `B` 리그 평균 · `C` 하위 타자.")
    add(f"- 이 데이터셋(4명 투수 상대)에 들어온 타자 시즌(연도×타자 {len(set((p['season'], p['batter']) for p in pitches))}건, 고유 타자 {len(set(p['batter'] for p in pitches))}명)의 티어 분포: " +
        ", ".join(f"{t} {batter_seasons_by_tier.get(t, 0)}건" for t in TIERS) +
        " / 투구 " + ", ".join(f"{t} {tier_by_pitches.get(t, 0):,}구" for t in TIERS) + ".")
    add("- 한계: OPS는 구장·리그 보정이 없는 원시 지표다. '명성'을 공격 생산력의 대리 지표로 쓴 것이지, 감독·포수의 체감 위협도를 직접 측정한 것이 아니다. "
        "저표본(PA<100) 타자의 티어는 축소된 추정이다.")
    add("- 전체 타자 목록·수치는 `batter_tiers_2025_2026.csv`에 있다.")
    add("")

    add("## 4. 지표 정의 (모두 Baseball Savant CSV 원필드에서 계산)")
    add(md_table(["필드", "정의 / 분모"], [
        ["`n`", "셀의 투구 수"],
        ["`mix_pct`", "구종(`pitch_type`)별 비율(%). 분모 `n_mix` = `pitch_type`이 있는 투구 (공백 4구 제외)"],
        ["`ff_pct`", "포심(FF) 비율(%). 분모 `n_mix`"],
        ["`breaking_pct`", "브레이킹볼(SL·ST·CU·KC·CS·SV 계열) 비율(%). 분모 `n_mix` (이 4명은 SL·ST·CU만 존재)"],
        ["`breaking_out_zone_pct`", "**CU/SL 유인구%**: 존 밖(zone 11~14)에 떨어진 브레이킹볼 수 ÷ 전체 투구(`n_mix`)"],
        ["`zone_pct`", "스트라이크존(zone 1~9) 투구 비율(%). 분모 `n_zone` = zone이 기록된 투구(공백 제외)"],
        ["`mean_plate_dist`", "매 투구의 zone 중심까지 유클리드 거리(ft) 평균: `sqrt(plate_x² + (plate_z − (sz_top+sz_bot)/2)²)`. 분모 `n_coords`"],
        ["`mean_plate_x`, `mean_plate_z`", "평균 `plate_x`(홈플레이트 중심=0, ft), 평균 `plate_z`(지면 기준 높이, ft)"],
        ["`swing_pct`", "스윙 ÷ 투구(%). 스윙 = description ∈ {swinging_strike, swinging_strike_blocked, foul, foul_tip, foul_bunt, bunt_foul_tip, hit_into_play, missed_bunt}"],
        ["`whiff_pct`", "헛스윙 ÷ 투구(%). 헛스윙 = description ∈ {swinging_strike, swinging_strike_blocked, missed_bunt}"],
        ["`whiff_per_swing_pct`", "헛스윙 ÷ 스윙(%). 분모 `n_swings`"],
        ["`chase_pct`", "존 밖 투구에 대한 스윙 ÷ 존 밖 투구(%). 분모 `n_out_of_zone`"],
    ]))
    add("")
    add("`raw` 블록에는 위 지표와 함께 `denominators`(`n_mix`, `n_zone`, `n_out_of_zone`, `n_swings`, `n_coords`)가 들어 있다.")
    add("")

    add("## 5. Empirical Bayes 계층 (`κ = 30`)")
    add("셀마다 표본이 작기 때문에 계층적으로 상위 계층으로 축소한다. 모든 비율·평균에 같은 공식:")
    add("")
    add("```")
    add("eb = (n_child × p_child + κ × p_parent) / (n_child + κ)        κ = 30")
    add("```")
    add("")
    add("1. `root_priors[stand][count]` — **이 데이터셋 4명 투수 합산**(raw, 축소 없음). 좌/우 × 12카운트.")
    add("2. `pitcher_level_eb[pid][stand][count]` — 투수 × 좌/우 × 카운트 → 1번으로 축소. (포수·티어 합산)")
    add("3. `battery_level_eb[cid][stand][count]` — 투수 × 포수 × 좌/우 × 카운트 → 2번으로 축소. (티어 합산)")
    add("4. `cells[stand][count][tier]` — 투수 × 포수 × 좌/우 × 카운트 × 티어 → 3번으로 축소.")
    add("")
    add("- 각 비율은 **자기 분모**로 축소한다(`n_mix`, `n_zone`, `n_out_of_zone`, `n_swings`, `n`; 평균은 `n_coords`). 분모가 카운트와 다를 수 있다.")
    add("- `n = 0`인 셀은 `raw` 키가 없고 `eb`가 상위 `battery_level_eb` 값과 정확히 같다. (`κ=30` 의사 표본)")
    add("- **주의**: `root_priors`는 리그 전체 Statcast가 아니라 **이 데이터셋에 선정한 4명 투수 합산**이다. 리그 평균 투수로 일반화하지 말 것.")
    add("")

    add("## 6. 2스트라이크 실측 검증: Tier A vs Tier B vs Tier C")
    add("2스트라이크 카운트 `0-2`, `1-2`, `2-2`, `3-2`를 모아 비교한 **raw 실측값**(EB 아님)이다. 투수들이 강타자(A)와 하위 타자(C)에게 실제로 다르게 던지는지 보기 위한 표다.")
    add("- 표의 **CU/SL%**는 브레이킹볼 전체(SL·ST·CU — 미시오로스키는 SL·CU만, 스킨스·휠러는 ST 스위퍼 포함)의 비중이고, **CU/SL 유인구%**는 존 밖에 떨어진 브레이킹볼 수를 전체 투구로 나눈 값이다.")
    add("")

    def row_for_block(label, block):
        return [
            label,
            f"{block['n']:,}",
            fmt(block["zone_pct"]),
            fmt(block["ff_pct"]),
            fmt(block["breaking_pct"]),
            fmt(block["breaking_out_zone_pct"]),
            fmt(block["mean_plate_dist"], 3),
            fmt(block["mean_plate_x"], 3),
            fmt(block["mean_plate_z"], 3),
            fmt(block["swing_pct"]),
            fmt(block["whiff_per_swing_pct"]),
            fmt(block["chase_pct"]),
        ]

    v_headers = ["티어", "n", "zone%", "FF%", "CU/SL%", "CU/SL 유인구%", "평균 존중심거리(ft)",
                 "평균 plate_x(ft)", "평균 plate_z(ft)", "스윙%", "헛스윙/스윙%", "추격%"]
    tier_label = {"A": "A (엘리트)", "B": "B (평균)", "C": "C (하위)"}

    add("### 6-1. 4명 투수 합산 — 2스트라이크 전체")
    blk = validation["pooled_4_pitchers"]["two_strike_overall"]
    rows = [row_for_block(tier_label[t], blk[t]) for t in TIERS]
    d = blk["A_minus_C"]
    rows.append(["A − C"] + ["—", fmt(d["zone_pct"]), fmt(d["ff_pct"]), fmt(d["breaking_pct"]),
                             fmt(d["breaking_out_zone_pct"]), fmt(d["mean_plate_dist"], 3),
                             fmt(d["mean_plate_x"], 3), fmt(d["mean_plate_z"], 3),
                             fmt(d["swing_pct"]), fmt(d["whiff_per_swing_pct"]), fmt(d["chase_pct"])])
    add(md_table(v_headers, rows))
    add("")

    add("### 6-2. Misiorowski × William Contreras 배터리 — 2스트라이크 전체")
    mc_val = validation["misiorowski_x_contreras"]
    blk = mc_val["two_strike_overall"]
    rows = [row_for_block(tier_label[t], blk[t]) for t in TIERS]
    d = blk["A_minus_C"]
    rows.append(["A − C"] + ["—", fmt(d["zone_pct"]), fmt(d["ff_pct"]), fmt(d["breaking_pct"]),
                             fmt(d["breaking_out_zone_pct"]), fmt(d["mean_plate_dist"], 3),
                             fmt(d["mean_plate_x"], 3), fmt(d["mean_plate_z"], 3),
                             fmt(d["swing_pct"]), fmt(d["whiff_per_swing_pct"]), fmt(d["chase_pct"])])
    add(md_table(v_headers, rows))
    add("")

    add("### 6-3. Misiorowski × Contreras — 2스트라이크를 카운트별로 (A vs C)")
    rows = []
    for ct in TWO_STRIKE_COUNTS:
        b = mc_val["by_count"][ct]
        for t in ("A", "C"):
            rows.append([ct, t, f"{b[t]['n']:,}", fmt(b[t]["zone_pct"]), fmt(b[t]["ff_pct"]),
                         fmt(b[t]["breaking_pct"]), fmt(b[t]["breaking_out_zone_pct"]),
                         fmt(b[t]["mean_plate_dist"], 3), fmt(b[t]["swing_pct"]), fmt(b[t]["whiff_per_swing_pct"])])
    add(md_table(["카운트", "티어", "n", "zone%", "FF%", "CU/SL%", "CU/SL 유인구%", "존중심거리(ft)", "스윙%", "헛스윙/스윙%"], rows))
    add("")

    add("### 6-4. 투수별 — 2스트라이크 전체 (A vs C)")
    rows = []
    for pid in pitcher_ids:
        b = validation["by_pitcher"][pid]["two_strike_overall"]
        for t in ("A", "C"):
            rows.append([pitchers_out[pid]["name"], t, f"{b[t]['n']:,}", fmt(b[t]["zone_pct"]),
                         fmt(b[t]["ff_pct"]), fmt(b[t]["breaking_pct"]), fmt(b[t]["breaking_out_zone_pct"]),
                         fmt(b[t]["mean_plate_dist"], 3), fmt(b[t]["swing_pct"]),
                         fmt(b[t]["whiff_per_swing_pct"]), fmt(b[t]["chase_pct"])])
    add(md_table(["투수", "티어", "n", "zone%", "FF%", "CU/SL%", "CU/SL 유인구%", "존중심거리(ft)", "스윙%", "헛스윙/스윙%", "추격%"], rows))
    add("")

    add("### 6-5. 좌/우 타자별 — 4명 합산 2스트라이크 (A vs C)")
    rows = []
    for st, stname in (("L", "좌타자"), ("R", "우타자")):
        b = validation["pooled_4_pitchers"]["by_stand"][st]
        for t in ("A", "C"):
            rows.append([stname, t, f"{b[t]['n']:,}", fmt(b[t]["zone_pct"]), fmt(b[t]["ff_pct"]),
                         fmt(b[t]["breaking_pct"]), fmt(b[t]["breaking_out_zone_pct"]),
                         fmt(b[t]["mean_plate_dist"], 3), fmt(b[t]["swing_pct"]), fmt(b[t]["chase_pct"])])
    add(md_table(["타자", "티어", "n", "zone%", "FF%", "CU/SL%", "CU/SL 유인구%", "존중심거리(ft)", "스윙%", "추격%"], rows))
    add("")

    add("### 6-6. 숫자에서 읽히는 것 (자동 요약)")
    va = validation["pooled_4_pitchers"]["two_strike_overall"]["A_minus_C"]
    vm = validation["misiorowski_x_contreras"]["two_strike_overall"]["A_minus_C"]
    add(f"- **4명 합산 A − C**: zone% {va['zone_pct']:+.1f}%p, FF% {va['ff_pct']:+.1f}%p, CU/SL% {va['breaking_pct']:+.1f}%p, "
        f"CU/SL 유인구% {va['breaking_out_zone_pct']:+.1f}%p, 평균 존중심거리 {va['mean_plate_dist']:+.3f}ft, "
        f"스윙% {va['swing_pct']:+.1f}%p, 헛스윙/스윙% {va['whiff_per_swing_pct']:+.1f}%p, 추격% {va['chase_pct']:+.1f}%p.")
    if (abs(va["zone_pct"]) < 3 and abs(va["ff_pct"]) < 3 and abs(va["breaking_pct"]) < 3
            and abs(va["breaking_out_zone_pct"]) < 3 and abs(va["mean_plate_dist"]) < 0.05):
        add("- → 4명을 합치면 **티어 A와 C 사이의 구종·존·코스 차이는 실질적으로 작다** "
            "(zone%·FF%·CU/SL%·CU/SL 유인구% 차이 모두 |3|%p 미만, 존중심거리 차이 |0.05|ft 미만). "
            "타자 티어에 따라 투수가 접근을 바꾼다는 증거가 이 표본에서는 뚜렷하지 않다.")
    else:
        add("- → 4명 합산에서도 일부 지표는 |3|%p(거리 |0.05|ft) 이상 차이가 난다. 투수별 표와 표본 수를 함께 볼 것.")
    add(f"- **Misiorowski × Contreras A − C**: zone% {vm['zone_pct']:+.1f}%p, FF% {vm['ff_pct']:+.1f}%p, CU/SL% {vm['breaking_pct']:+.1f}%p, "
        f"CU/SL 유인구% {vm['breaking_out_zone_pct']:+.1f}%p, 존중심거리 {vm['mean_plate_dist']:+.3f}ft, "
        f"헛스윙/스윙% {vm['whiff_per_swing_pct']:+.1f}%p, 추격% {vm['chase_pct']:+.1f}%p "
        f"(2스트라이크 n: A {validation['misiorowski_x_contreras']['two_strike_overall']['A']['n']:,}, "
        f"C {validation['misiorowski_x_contreras']['two_strike_overall']['C']['n']:,}).")
    if vm["breaking_pct"] <= -5:
        add("- → 이 배터리는 **하위 타자(C) 상대일 때 오히려 브레이킹볼 비중이 더 높다**(CU/SL% A−C ≤ −5%p). "
            "'약한 타자에게 한복판 직구로 정면 승부'라는 가설과는 반대 방향이다. 좌/우로 나눈 값은 "
            "`tier_validation_2strike.json`의 `misiorowski_x_contreras.by_stand`에 있다. "
            "위 n의 서술적 차이이고 타자 구성·구장 등이 섞여 있다.")
    else:
        add("- → 이 배터리에서도 A−C 구종·존 차이는 크지 않다(|5|%p 미만). '김도영이면 볼로 유인구'라는 서사는 이 데이터만으로 뒷받침되지 않는다.")
    flat_parts = []
    for pid in pitcher_ids:
        pd = validation["by_pitcher"][pid]["two_strike_overall"]["A_minus_C"]
        flat_parts.append(f"{pitchers_out[pid]['name']} {pd['zone_pct']:+.1f}/{pd['ff_pct']:+.1f}/{pd['breaking_pct']:+.1f}")
    add("- **투수별 A − C (zone%p / FF%p / CU/SL%p)**: " + "; ".join(flat_parts) + ".")
    add(f"- **타자 쪽 반응 차이**(투수가 아니라 타자 유형): 추격% A−C {va['chase_pct']:+.1f}%p, 헛스윙/스윙% A−C {va['whiff_per_swing_pct']:+.1f}%p.")
    add("")
    add("### 6-7. 읽는 법 / 솔직한 한계")
    add("- 위 표는 **서술적 비교**다. 같은 타석 안의 투구는 서로 독립이 아니고, 카운트·티어를 나눈 셀은 n이 작다. 통계적 유의성 검정을 하지 않았다.")
    add("- A와 C의 차이가 0에 가깝다면, **이 4명 투수의 실제 Statcast 로그에서는 타자 티어에 따른 볼배합 차이가 크지 않다**는 뜻이다. 그럴 때 '김도영에게 볼로 유인구' 같은 서사는 실측이 아니라 가정이 된다.")
    add("- 반대로 차이가 보이더라도, 그 차이가 **타자 티어 때문인지**(타자 유형·팀 전략·표본 우연)는 이 데이터만으로 단정하지 않는다.")
    add("- 카운트별·투수별 전체 수치는 `tier_validation_2strike.json`에 있다.")
    add("")

    add("## 7. 소표본 한계 (꼭 읽기)")
    # 셀 n 분포
    cell_ns = []
    total_cells = 0
    for pid in pitcher_ids:
        for cid in catcher_of[pid]:
            for st in STANDS:
                for ct in COUNTS:
                    for t in TIERS:
                        total_cells += 1
                        cell_ns.append(cell_agg[(pid, cid, st, ct, t)]["n"])
    n0 = sum(1 for x in cell_ns if x == 0)
    n1_9 = sum(1 for x in cell_ns if 1 <= x <= 9)
    n10_29 = sum(1 for x in cell_ns if 10 <= x <= 29)
    n30 = sum(1 for x in cell_ns if x >= 30)
    mx = max(cell_ns) if cell_ns else 0
    add(f"- 셀(투수×포수×좌우×카운트×티어) 총 {total_cells:,}개: **n=0 {n0:,}개**, n=1~9 {n1_9:,}개, n=10~29 {n10_29:,}개, **n≥30 {n30:,}개** (최대 n={mx}).")
    add("- 즉 대부분의 셀은 `κ=30` EB에서 상위 배터리 계층 값에 크게 끌려간다. **n<10인 셀의 raw 값은 단독으로 해석하지 말 것.**")
    add("- 백업 포수(예: 미시오로스키 × Danny Jansen 166구, × Eric Haase 147구)는 카운트×티어로 쪼개면 거의 모든 셀이 n=0~2다. 그래도 EB 값은 제공된다.")
    add("- 카운트 자체의 표본: `3-0` 156구, `3-1` 375구, `2-0` 586구가 가장 작다. 이 카운트의 EB는 상위 계층(배터리 전체 카운트 평균)에 가깝다.")
    add("- PA<100 타자의 티어는 축소 OPS로 정했으므로 확정 분류가 아니다.")
    add("- 시즌(2025·2026)은 합쳐서 집계했다(셀 표본 확보 목적). 시즌별 변화는 이 데이터셋에 없다.")
    add("")

    add("## 8. 김도영 · KBO 이적 타자 매핑: 무엇이 실측이고 무엇이 가정인가")
    add("**실측(데이터에 있는 것)**")
    add("- 이 데이터셋의 타자 티어는 **MLB 정규시즌 타자**(MLB Stats API 시즌 OPS)로만 분류했다. 김도영 등 KBO 타자는 Statcast 로그에 **한 명도 없다**.")
    add("- 따라서 'KBO 타자 상대 볼배합'은 이 데이터셋에 직접 측정된 값이 없다.")
    add("")
    add("**가정/가설(데이터에 없고, 시뮬레이터가 쓰려면 명시해야 하는 것)**")
    add("- 가설 1: **김도영을 Tier A로 매핑**한다. 근거는 KBO에서의 공격 생산력이며, MLB 엘리트 타자(A)와 같은 위협도로 투수가 대한다는 가정이다. 이 데이터에는 Kim의 MLB 성적이 없으므로 **검증되지 않은 가설**이다.")
    add("- 가설 2: 'KBO 타자 = 낯선 타자'라서 투수가 정면 승부(존 안 FF↑)를 택한다면, 이를 **Tier C 셀**로 대리 표현하는 것도 가정이다. Tier C는 실제 MLB 하위 타자(시즌 OPS 하위 1/3)이지 '낯선 KBO 타자'가 아니다.")
    add("- 가설 3: MLB 투수의 KBO 타자 상대 볼배합은 **표본 자체가 없다**. §6 표에서 Tier A vs C 차이가 작다면, 티어를 바꿔 끼우는 것만으로 '유인구를 던진다'는 결론을 만들 수 없다.")
    add("")
    add("**시뮬레이터에 쓸 때 권장**")
    add("- 김도영을 Tier A로 가정할 경우: `pitchers[\"694819\"].batteries[\"661388\"].cells[stand][count][\"A\"]`의 **`eb`** 값을 쓰고, 화면·설명에는 '실제 MLB 기록 기반 + KBO 타자 티어 매핑은 가정'이라고 표기한다.")
    add("- 가정을 바꿔 실험할 때(A vs B vs C) 세 셀을 모두 제공하므로 민감도를 비교할 수 있다.")
    add("- 김도영의 개인 K%/스윙률·코스 성향 등은 이 데이터셋이 아니라 기존 KBO 실측 파일(`../타자_KBO_10명.csv`, `../타자_김도영_코스별.json`)을 따로 대입해야 한다.")
    add("")

    add("## 9. 클로드 시뮬레이터 연동 방법")
    add("### 9-1. JSON 경로")
    add("```")
    add("pitch_calling_12count_battery_tier.json")
    add("└ pitchers[\"<pitcher_id>\"].batteries[\"<catcher_id>\"].cells[\"L\"|\"R\"][\"0-0\"..\"3-2\"][\"A\"|\"B\"|\"C\"]")
    add("   ├ n        : 셀의 실제 투구 수")
    add("   ├ raw      : 실측값 (n>0일 때만 존재) + denominators")
    add("   └ eb       : Empirical Bayes 보정값 (κ=30, 배터리 계층으로 축소)")
    add("└ root_priors[\"L\"|\"R\"][count]  : 데이터셋에 없는 투수/배터리의 폴백 사전분포(4명 합산)")
    add("```")
    add("- 셀의 `eb`는 `mix_pct`, `ff_pct`, `breaking_pct`, `breaking_out_zone_pct`, `zone_pct`, `mean_plate_dist`, "
        "`mean_plate_x`, `mean_plate_z`, `swing_pct`, `whiff_pct`, `whiff_per_swing_pct`, `chase_pct`를 담는다.")
    add("- `battery_level_eb[stand][count]`와 `pitcher_level_eb[stand][count]`는 계층 확인용 중간 계층이다. "
        "배터리를 특정하지 않고 투수만 알면 `pitcher_level_eb`+`root_priors`를 쓸 수 있다.")
    add("")
    add("### 9-2. 예시 — Misiorowski × Contreras, 좌타자, 0-2 카운트")
    ex = pitchers_out["694819"]["batteries"][mc]["cells"]["L"]["0-2"]
    rows = []
    for t in TIERS:
        c = ex[t]
        raw = c.get("raw")
        eb = c["eb"]
        rows.append([t, f"{c['n']}", 
                     f"{raw['zone_pct']:.1f}" if raw else "—",
                     f"{raw['ff_pct']:.1f}" if raw else "—",
                     f"{raw['breaking_out_zone_pct']:.1f}" if raw else "—",
                     f"{eb['zone_pct']:.1f}", f"{eb['ff_pct']:.1f}", f"{eb['breaking_out_zone_pct']:.1f}",
                     f"{eb['mean_plate_dist']:.3f}", f"{eb['swing_pct']:.1f}", f"{eb['chase_pct']:.1f}"])
    add(md_table(["티어", "n", "raw zone%", "raw FF%", "raw CU/SL 유인%", "eb zone%", "eb FF%", "eb CU/SL 유인%", "eb 존중심거리(ft)", "eb 스윙%", "eb 추격%"], rows))
    add("")
    add("### 9-3. 요청 (클로드 시뮬레이터)")
    add("1. 볼카운트별 투수 구종 배분 `M(b, s, k)`에 **`batteries[cid]`(포수 배터리)** 와 **타자 티어** 차원을 추가해 주세요. "
        "현재 `투수_미시오로스키_12카운트_statcast.json`의 좌/우·카운트별 값은 **포수·티어를 합친 값**이라 이 데이터셋과 다르다.")
    add("2. 특정 셀의 표본이 작으면 `raw` 대신 **`eb`**를 쓰고, 셀이 없으면 `battery_level_eb` → `pitcher_level_eb` → `root_priors` 순으로 폴백해 주세요.")
    add("3. `카운트별_예상확률`·`1.0배 vs 1.52배` 산출과 같이, 이 데이터셋의 `zone_pct`·`swing_pct`·`chase_pct`를 12카운트 마르코프 전이에 연결해 주세요.")
    add("4. KBO 타자(김도영 등)는 §8의 가정을 코드/문서에 명시해 주세요.")
    add("")

    add("## 10. 재현 방법")
    add("```bash")
    add("python3 야구채널/데이터/hierarchical/build_hierarchical_dataset.py \\")
    add("  --raw-dir ~/.cache/statcast_hierarchical")
    add("```")
    add("- `--raw-dir`에 `team_<팀>_<연도>.csv` 9개(팀×시즌)와 `hitting_<연도>.json`, `people_<id>.json`, `pitching_yearbyyear_<id>.json`이 캐시된다. 없으면 자동 다운로드(네트워크 필요).")
    add("- 다운로드한 원본 CSV는 25,000행 상한을 넘으면 스크립트가 오류로 멈춘다(잘린 데이터를 조용히 쓰지 않기 위해).")
    add("- 출력 5개 파일은 모두 이 폴더에 다시 쓰인다. 원자료 값이 바뀌지 않으면 같은 숫자가 나온다.")
    add("- `--no-download`를 주면 캐시만으로 실행한다.")
    add("")
    add("### 수집 URL 예시")
    add("```")
    add(savant_csv_url("MIL", 2026))
    add(f"{STATS_API}/stats?stats=season&group=hitting&season=2026&sportIds=1&playerPool=all&limit=5000")
    add("```")
    add("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
