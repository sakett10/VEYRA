"""Leakage-safe regime-group construction, split manifest generation, and validation (T006/D013)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from veyra.data.constants import EXPECTED_CYCLES, RAW_PROFILE_SHA256

SPLIT_SEED = 20261201
PURGE_MARGIN_M = 3

PRIMARY_VAL_GROUPS: tuple[int, ...] = (1, 11, 16, 17, 23, 32, 34, 38)
PRIMARY_TEST_GROUPS: tuple[int, ...] = (5, 9, 14, 21, 25, 29, 30, 36)

SENSITIVITY_ASSIGNMENTS: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] = {
    "A2": ((3, 8, 9, 19, 23, 24, 28, 30), (1, 6, 11, 12, 16, 21, 32, 33)),
    "A3": ((8, 9, 15, 16, 17, 30, 34, 36), (1, 3, 11, 19, 20, 24, 28, 32)),
}

INNER_FOLDS: dict[str, tuple[int, ...]] = {
    "inner_F1": (2, 6, 18, 20, 28),
    "inner_F2": (3, 7, 15, 27, 35),
    "inner_F3": (4, 8, 19, 24, 31),
    "inner_F4": (10, 12, 22, 33, 37),
}


@dataclass(frozen=True)
class RegimeGroup:
    group_id: int
    start: int
    end: int
    length: int
    group_type: str  # "SW" or "CS"
    cs_kind: str  # "none", "cold_start", or "cooler_relaxation"
    cooler: int
    accumulator: int
    pump: int
    group_name: str


def _contiguous_runs(keys: list[tuple[int, ...]] | list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    start = 0
    n = len(keys)
    for i in range(1, n + 1):
        if i == n or keys[i] != keys[start]:
            out.append((start, i - 1))
            start = i
    return out


def build_regime_groups(profile_df: pd.DataFrame) -> list[RegimeGroup]:
    """Construct the 39 contiguous operating-regime groups from profile.txt (D013)."""
    c = profile_df["cooler"].to_numpy()
    a = profile_df["accumulator"].to_numpy()
    p = profile_df["pump"].to_numpy()
    s = profile_df["stable"].to_numpy()

    cap_runs = _contiguous_runs(list(zip(c.tolist(), a.tolist(), p.tolist(), strict=True)))
    raw_groups: list[dict] = []
    i = 0
    while i < len(cap_runs):
        start, end = cap_runs[i]
        all_unstable = bool(s[start : end + 1].min() == 1)
        first_or_cooler_change = i == 0 or int(c[start]) != int(c[cap_runs[i - 1][1]])
        if all_unstable and first_or_cooler_change:
            j = i
            while j + 1 < len(cap_runs):
                nxt_s, nxt_e = cap_runs[j + 1]
                if int(s[nxt_s : nxt_e + 1].min()) != 1:
                    break
                j += 1
            raw_groups.append(
                {
                    "start": start,
                    "end": cap_runs[j][1],
                    "group_type": "CS",
                    "cs_kind": "cold_start" if start == 0 else "cooler_relaxation",
                    "cooler": int(c[start]),
                    "accumulator": -1,
                    "pump": -1,
                }
            )
            i = j + 1
        elif all_unstable:
            raw_groups[-1]["end"] = end
            i += 1
        else:
            raw_groups.append(
                {
                    "start": start,
                    "end": end,
                    "group_type": "SW",
                    "cs_kind": "none",
                    "cooler": int(c[start]),
                    "accumulator": int(a[start]),
                    "pump": int(p[start]),
                }
            )
            i += 1

    groups: list[RegimeGroup] = []
    for gid, g in enumerate(raw_groups):
        length = g["end"] - g["start"] + 1
        name = (
            f"CS(c={g['cooler']},{g['cs_kind']})"
            if g["group_type"] == "CS"
            else f"SW(c={g['cooler']},a={g['accumulator']},p={g['pump']})"
        )
        groups.append(
            RegimeGroup(
                group_id=gid,
                start=g["start"],
                end=g["end"],
                length=length,
                group_type=g["group_type"],
                cs_kind=g["cs_kind"],
                cooler=g["cooler"],
                accumulator=g["accumulator"],
                pump=g["pump"],
                group_name=name,
            )
        )
    return groups


def _split_map_from_sets(
    groups: list[RegimeGroup], val_set: set[int], test_set: set[int]
) -> dict[int, str]:
    return {
        g.group_id: (
            "val" if g.group_id in val_set else "test" if g.group_id in test_set else "train"
        )
        for g in groups
    }


def _assign_splits_for_id(
    groups: list[RegimeGroup],
    assignment_id: str,
) -> dict[int, str]:
    if assignment_id == "primary":
        return _split_map_from_sets(groups, set(PRIMARY_VAL_GROUPS), set(PRIMARY_TEST_GROUPS))
    if assignment_id in SENSITIVITY_ASSIGNMENTS:
        val_t, test_t = SENSITIVITY_ASSIGNMENTS[assignment_id]
        return _split_map_from_sets(groups, set(val_t), set(test_t))
    if assignment_id.startswith("loco_c"):
        held_cooler = int(assignment_id.removeprefix("loco_c"))
        if held_cooler not in (3, 20, 100):
            raise ValueError(f"Unsupported LOCO cooler level: {held_cooler}")
        primary_test = set(PRIMARY_TEST_GROUPS)
        return {
            g.group_id: (
                "test"
                if g.cooler == held_cooler
                else ("excluded_primary_test" if g.group_id in primary_test else "train")
            )
            for g in groups
        }
    if assignment_id in INNER_FOLDS:
        val_set = set(INNER_FOLDS[assignment_id])
        hold_set = set(PRIMARY_VAL_GROUPS) | set(PRIMARY_TEST_GROUPS)
        return {
            g.group_id: (
                "excluded_outer_holdout"
                if g.group_id in hold_set
                else ("val" if g.group_id in val_set else "train")
            )
            for g in groups
        }
    raise ValueError(f"Unknown assignment_id: {assignment_id!r}")


def build_split_manifest(
    profile_df: pd.DataFrame,
    ps4_data: np.ndarray | None = None,
    assignment_id: str = "primary",
    profile_sha256: str = RAW_PROFILE_SHA256,
) -> pd.DataFrame:
    """Build the cycle-level split manifest for a single assignment_id."""
    n = len(profile_df)
    if n != EXPECTED_CYCLES:
        raise ValueError(f"Expected {EXPECTED_CYCLES} rows, got {n}")

    groups = build_regime_groups(profile_df)
    group_map = _assign_splits_for_id(groups, assignment_id)

    gid_arr = np.empty(n, dtype=np.int64)
    gtype_arr = np.empty(n, dtype=object)
    gname_arr = np.empty(n, dtype=object)
    cskind_arr = np.empty(n, dtype=object)
    cig_arr = np.empty(n, dtype=np.int64)
    cs_offset_arr = np.full(n, -1, dtype=np.int64)
    split_arr = np.empty(n, dtype=object)

    c = profile_df["cooler"].to_numpy()
    a = profile_df["accumulator"].to_numpy()
    p = profile_df["pump"].to_numpy()
    s = profile_df["stable"].to_numpy()

    is_first_of_sweep = np.zeros(n, dtype=bool)
    is_acc_tail = np.zeros(n, dtype=bool)

    for g in groups:
        sl = slice(g.start, g.end + 1)
        gid_arr[sl] = g.group_id
        gtype_arr[sl] = g.group_type
        gname_arr[sl] = g.group_name
        cskind_arr[sl] = g.cs_kind
        cig_arr[sl] = np.arange(g.length, dtype=np.int64)
        split_arr[sl] = group_map[g.group_id]
        if g.group_type == "CS":
            cs_offset_arr[sl] = np.arange(g.length, dtype=np.int64)
        else:
            is_first_of_sweep[g.start] = True
            # Trailing all-stable=1 accumulator-settling cycles attached to preceding pump-0 sweep
            if g.length == 51:
                is_acc_tail[g.end - 9 : g.end + 1] = True

    # Nearest distance to any cycle of a different active split
    dist_other = np.full(n, n, dtype=np.int64)
    active_splits = ("train", "val", "test")
    for sp_name in active_splits:
        other_idx = np.where((split_arr != sp_name) & np.isin(split_arr, active_splits))[0]
        mine_idx = np.where(split_arr == sp_name)[0]
        if len(other_idx) > 0 and len(mine_idx) > 0:
            # Broadcast abs diff (len(mine) <= 1500, len(other) <= 1500 -> trivial)
            d = np.abs(mine_idx[:, None] - other_idx[None, :]).min(axis=1)
            dist_other[mine_idx] = d

    # For inner folds, also enforce purge relative to outer val/test cycles
    if assignment_id in INNER_FOLDS:
        outer_hold = np.where(split_arr == "excluded_outer_holdout")[0]
        tr_idx = np.where(split_arr == "train")[0]
        if len(outer_hold) > 0 and len(tr_idx) > 0:
            d_outer = np.abs(tr_idx[:, None] - outer_hold[None, :]).min(axis=1)
            dist_other[tr_idx] = np.minimum(dist_other[tr_idx], d_outer)

    purged = (split_arr == "train") & (dist_other <= PURGE_MARGIN_M)
    edge = np.isin(split_arr, ("val", "test")) & (dist_other <= PURGE_MARGIN_M)

    if ps4_data is not None:
        ps4_native_zero = np.all(ps4_data == 0.0, axis=1)
    else:
        ps4_native_zero = np.zeros(n, dtype=bool)

    df = pd.DataFrame(
        {
            "assignment_id": assignment_id,
            "cycle_index": profile_df["cycle_index"].to_numpy(),
            "group_id": gid_arr,
            "group_name": gname_arr,
            "group_type": gtype_arr,
            "cs_kind": cskind_arr,
            "cycle_in_group": cig_arr,
            "split": split_arr,
            "purge_margin_m": PURGE_MARGIN_M,
            "purged_from_training": purged,
            "edge": edge,
            "dist_to_nearest_other_split": dist_other,
            "cooler": c,
            "valve": profile_df["valve"].to_numpy(),
            "pump": p,
            "accumulator": a,
            "stable": s,
            "is_first_cycle_of_sweep": is_first_of_sweep,
            "is_acc_settling_tail": is_acc_tail,
            "cs_offset": cs_offset_arr,
            "ps4_native_zero": ps4_native_zero,
            "profile_sha256": profile_sha256,
            "seed": SPLIT_SEED,
        }
    )
    return df


def build_full_manifest(
    profile_df: pd.DataFrame,
    ps4_data: np.ndarray | None = None,
    profile_sha256: str = RAW_PROFILE_SHA256,
) -> pd.DataFrame:
    """Build long-format manifest across primary, A2, A3, LOCO folds, and inner K-folds."""
    assignment_ids = (
        "primary",
        "A2",
        "A3",
        "loco_c3",
        "loco_c20",
        "loco_c100",
        "inner_F1",
        "inner_F2",
        "inner_F3",
        "inner_F4",
    )
    frames = [
        build_split_manifest(
            profile_df,
            ps4_data=ps4_data,
            assignment_id=aid,
            profile_sha256=profile_sha256,
        )
        for aid in assignment_ids
    ]
    return pd.concat(frames, axis=0, ignore_index=True)


def validate_split_manifest(manifest_df: pd.DataFrame) -> None:
    """Run hard leakage and integrity checks (L1-L9) on primary, A2, and A3 assignments."""
    for aid in ("primary", "A2", "A3"):
        sub = manifest_df[manifest_df["assignment_id"] == aid].sort_values("cycle_index")
        if len(sub) != EXPECTED_CYCLES:
            raise AssertionError(f"{aid}: expected {EXPECTED_CYCLES} rows, got {len(sub)}")
        sp = sub["split"].to_numpy()
        # L1: every cycle assigned train/val/test
        if not set(sp).issubset({"train", "val", "test"}):
            raise AssertionError(f"{aid}: unexpected split labels {set(sp)}")
        # L2: groups contiguous, disjoint, and cover all cycles
        gids = sub["group_id"].to_numpy()
        gid_runs = _contiguous_runs(gids.tolist())
        is_contiguous = len(gid_runs) == len(set(gids.tolist()))
        covers_all = gid_runs[0][0] == 0 and gid_runs[-1][1] == len(sub) - 1
        if not (is_contiguous and covers_all):
            raise AssertionError(f"{aid}: regime groups are not contiguous and covering")
        # L3: no regime group divided
        if sub.groupby("group_id")["split"].nunique().max() != 1:
            raise AssertionError(f"{aid}: regime group divided across splits")
        # L4: no 4-condition run divided
        keys4 = list(
            zip(
                sub["cooler"].tolist(),
                sub["valve"].tolist(),
                sub["pump"].tolist(),
                sub["accumulator"].tolist(),
                strict=True,
            )
        )
        for s, e in _contiguous_runs(keys4):
            if len(set(sp[s : e + 1])) != 1:
                raise AssertionError(f"{aid}: 4-condition run {s}..{e} divided across splits")
        # L5: no val/test adjacent pair
        if any({sp[i], sp[i + 1]} == {"val", "test"} for i in range(len(sp) - 1)):
            raise AssertionError(f"{aid}: adjacent val/test pair found")
        # L6: every split contains every factor level
        for sp_name in ("train", "val", "test"):
            part = sub[sub["split"] == sp_name]
            if set(part["cooler"]) != {3, 20, 100}:
                raise AssertionError(f"{aid}/{sp_name}: missing cooler levels")
            if set(part["accumulator"]) != {90, 100, 115, 130}:
                raise AssertionError(f"{aid}/{sp_name}: missing accumulator levels")
            if set(part["pump"]) != {0, 1, 2}:
                raise AssertionError(f"{aid}/{sp_name}: missing pump levels")
            if set(part["valve"]) != {73, 80, 90, 100}:
                raise AssertionError(f"{aid}/{sp_name}: missing valve levels")
            # L7: stable=1 retained (>= 20 per split)
            if int(part["stable"].sum()) < 20:
                raise AssertionError(f"{aid}/{sp_name}: insufficient stable=1 cycles")
        # L8: all CS episodes in train
        cs_splits = set(sub[sub["group_type"] == "CS"]["split"].unique())
        if cs_splits != {"train"}:
            raise AssertionError(f"{aid}: CS episodes not strictly in train: {cs_splits}")
        # L9: val and test each 14-19%
        for sp_name in ("val", "test"):
            frac = float((sp == sp_name).mean())
            if not (0.14 <= frac <= 0.19):
                raise AssertionError(
                    f"{aid}/{sp_name}: split fraction {frac:.3f} out of [0.14, 0.19]"
                )
