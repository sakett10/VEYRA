#!/usr/bin/env python
"""T006 design-time analysis for the VEYRA leakage-safe split strategy.

READ-ONLY. Writes nothing. Does not create split manifests or processed data. Trains no models.

Modes
  (default)           labels-only: group construction, explicit assignment verification, leakage checks,
                      strategy comparison (random / chronological / run-level / regime-group), coverage tables.
  --features          additionally reads the 14 physical raw channels to report descriptive temporal-dependence,
                      boundary-adjacency and distribution-shift diagnostics (no model, no performance metric).
  --reproduce-search  re-runs the seeded constrained search that produced the primary assignment and compares.

Authoritative split assignment = the explicit tables below (PRIMARY_*), not the search.
"""
import argparse
import hashlib
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "uci_hydraulic_447"
EXT = RAW / "extracted"
SEED = 20261201
PURGE_M = 3
CHANNELS = ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1", "FS2", "TS1", "TS2", "TS3", "TS4", "VS1"]
SHA = {
    "archive/condition+monitoring+of+hydraulic+systems.zip": "24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2",
    "extracted/profile.txt": "867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a",
}

# ---- explicit, authoritative assignment (group ids from build_groups(); all other groups -> train) ----
PRIMARY_VAL = [1, 11, 16, 17, 23, 32, 34, 38]
PRIMARY_TEST = [5, 9, 14, 21, 25, 29, 30, 36]
SENSITIVITY = {  # same hard constraints; ranks 2 and 3 of the seeded search; sensitivity use only
    "A2": ([3, 8, 9, 19, 23, 24, 28, 30], [1, 6, 11, 12, 16, 21, 32, 33]),
    "A3": ([8, 9, 15, 16, 17, 30, 34, 36], [1, 3, 11, 19, 20, 24, 28, 32]),
}

prof = np.loadtxt(EXT / "profile.txt", delimiter="\t", dtype=int)
N = len(prof)
C, V, P, A, S = prof.T


def runs(keys):
    out, s = [], 0
    for i in range(1, N + 1):
        if i == N or keys[i] != keys[s]:
            out.append((s, i - 1))
            s = i
    return out


def build_groups():
    """Regime groups. SW = (cooler, accumulator, pump) sweep run (+ the all-unstable accumulator-settling run that
    follows it within the same cooler block). CS = cooler-settling episode (first run of the experiment or first run
    after a cooler change, plus the all-unstable runs that immediately follow)."""
    cap = runs(list(zip(C.tolist(), A.tolist(), P.tolist())))
    groups, i = [], 0
    while i < len(cap):
        s, e = cap[i]
        all_unst = S[s:e + 1].min() == 1
        first_or_cooler_change = i == 0 or C[s] != C[cap[i - 1][1]]
        if all_unst and first_or_cooler_change:
            j = i
            while j + 1 < len(cap) and S[cap[j + 1][0]:cap[j + 1][1] + 1].min() == 1:
                j += 1
            groups.append(dict(start=s, end=cap[j][1], type="CS", c=int(C[s])))
            i = j + 1
        elif all_unst:
            groups[-1]["end"] = e
            i += 1
        else:
            groups.append(dict(start=s, end=e, type="SW", c=int(C[s]), a=int(A[s]), p=int(P[s])))
            i += 1
    for k, g in enumerate(groups):
        g["id"], g["len"] = k, g["end"] - g["start"] + 1
    assert sum(g["len"] for g in groups) == N
    return groups


GROUPS = build_groups()
GID = np.zeros(N, int)
for g in GROUPS:
    GID[g["start"]:g["end"] + 1] = g["id"]
RUN4 = runs(list(zip(C.tolist(), V.tolist(), P.tolist(), A.tolist())))
STABLE1_RUNS = [(s, e) for (s, e) in runs(S.tolist()) if S[s] == 1]


def split_array(val_ids, test_ids):
    m = {g["id"]: ("val" if g["id"] in val_ids else "test" if g["id"] in test_ids else "train") for g in GROUPS}
    return np.array([m[GID[i]] for i in range(N)], dtype=object), m


def purge_sets(sp, m=PURGE_M):
    hold = np.isin(sp, ["val", "test"])
    tr = sp == "train"
    purge = [i for i in range(N) if tr[i] and hold[max(0, i - m):i + m + 1].any()]
    edge = [i for i in range(N) if hold[i] and tr[max(0, i - m):i + m + 1].any()]
    return purge, edge


def check(name, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")
    return ok


def leakage_checks(val_ids, test_ids, label):
    print(f"\nLeakage / integrity checks for {label}")
    sp, gmap = split_array(val_ids, test_ids)
    ok = True
    ok &= check("L1 every cycle 0..%d assigned exactly one split" % (N - 1), set(sp) <= {"train", "val", "test"} and len(sp) == N)
    ok &= check("L2 groups contiguous, disjoint, cover all cycles", [g["start"] for g in GROUPS][0] == 0 and
                all(GROUPS[k]["end"] + 1 == GROUPS[k + 1]["start"] for k in range(len(GROUPS) - 1)) and GROUPS[-1]["end"] == N - 1)
    ok &= check("L3 no regime group divided across splits", all(len(set(sp[g["start"]:g["end"] + 1])) == 1 for g in GROUPS))
    ok &= check("L4 no contiguous (cooler,valve,pump,acc) run divided", all(len(set(sp[s:e + 1])) == 1 for s, e in RUN4), f"({len(RUN4)} runs)")
    ok &= check("L5 no val/test adjacent cycle pair", not any({sp[i], sp[i + 1]} == {"val", "test"} for i in range(N - 1)))
    miss = {nm: [f"{lab}={lv}" for lab, arr, levs in (("c", C, (3, 20, 100)), ("a", A, (130, 115, 100, 90)), ("p", P, (0, 1, 2)), ("v", V, (73, 80, 90, 100)))
                 for lv in levs if not ((arr == lv) & (sp == nm)).any()] for nm in ("train", "val", "test")}
    ok &= check("L6 every split contains every cooler/accumulator/pump/valve level", all(not v for v in miss.values()), str(miss))
    s1 = {nm: int(S[sp == nm].sum()) for nm in ("train", "val", "test")}
    ok &= check("L7 stable=1 cycles retained in every split (none discarded)", all(v >= 20 for v in s1.values()) and sum(s1.values()) == int(S.sum()), str(s1))
    ok &= check("L8 all three cooler-settling episodes in train", all(gmap[g["id"]] == "train" for g in GROUPS if g["type"] == "CS"))
    sh = {nm: round(float((sp == nm).mean()), 3) for nm in ("train", "val", "test")}
    ok &= check("L9 val and test each hold 14-19% of cycles", all(0.14 <= sh[k] <= 0.19 for k in ("val", "test")), str(sh))
    cross_s1 = [(s, e) for (s, e) in STABLE1_RUNS if len(set(sp[s:e + 1])) > 1]
    print(f"  [INFO] stable=1 contiguous runs spanning a split boundary: {len(cross_s1)} {cross_s1}")
    purge, edge = purge_sets(sp)
    print(f"  [INFO] purge m={PURGE_M}: {len(purge)} train cycles flagged (stable=1: {int(S[purge].sum())}); holdout edge cycles: {len(edge)} "
          f"(val {sum(sp[i] == 'val' for i in edge)}, test {sum(sp[i] == 'test' for i in edge)})")
    return ok, sp


def integrity_of_raw():
    print("\nRaw-data integrity")
    ok = True
    for rel, exp in SHA.items():
        h = hashlib.sha256()
        with open(RAW / rel, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        ok &= check(f"sha256 {rel}", h.hexdigest() == exp)
    return ok


def strategy_metrics(sp):
    sp = np.array(sp, dtype=object)
    hold, tr = np.isin(sp, ["val", "test"]), sp == "train"
    near_tr = np.array([tr[max(0, i - PURGE_M):i + PURGE_M + 1].any() for i in range(N)])
    miss = {nm: [f"{lab}={lv}" for lab, arr, levs in (("c", C, (3, 20, 100)), ("a", A, (130, 115, 100, 90)), ("p", P, (0, 1, 2)), ("v", V, (73, 80, 90, 100)))
                 for lv in levs if not ((arr == lv) & (sp == nm)).any()] for nm in ("train", "val", "test")}
    st_tr = set(zip(C[tr].tolist(), V[tr].tolist(), P[tr].tolist(), A[tr].tolist()))
    tst = np.where(sp == "test")[0]
    seen = lambda idx: round(100 * np.mean([(C[i], V[i], P[i], A[i]) in st_tr for i in idx]), 1) if len(idx) else float("nan")
    return dict(
        groups_divided=f"{sum(len(set(sp[g['start']:g['end'] + 1])) > 1 for g in GROUPS)}/{len(GROUPS)}",
        runs4_divided=f"{sum(len(set(sp[s:e + 1])) > 1 for s, e in RUN4)}/{len(RUN4)}",
        holdout_exposed_pct=round(100 * int((hold & near_tr).sum()) / int(hold.sum()), 1),
        val_test_adjacent_pairs=sum(1 for i in range(N - 1) if {sp[i], sp[i + 1]} == {"val", "test"}),
        test_states_seen_in_train_pct_stable0=seen([i for i in tst if S[i] == 0]),
        test_states_seen_in_train_pct_stable1=seen([i for i in tst if S[i] == 1]),
        missing_levels={k: v for k, v in miss.items() if v},
        cycles=dict(Counter(sp.tolist())),
    )


def compare_strategies(sp_g):
    rng = np.random.default_rng(SEED)
    perm = rng.permutation(N)
    R = np.empty(N, object)
    R[perm[:int(.6 * N)]], R[perm[int(.6 * N):int(.8 * N)]], R[perm[int(.8 * N):]] = "train", "val", "test"
    T = np.array(["train"] * 1323 + ["val"] * 441 + ["test"] * 441, dtype=object)
    B = np.empty(N, object)
    acc = 0
    for k in rng.permutation(len(RUN4)):
        s, e = RUN4[k]
        B[s:e + 1] = "train" if acc < .6 * N else "val" if acc < .8 * N else "test"
        acc += e - s + 1
    print("\nStrategy comparison (labels/index structure only; seeded; no model performance)")
    for k, sp in {"R random-cycle 60/20/20": R, "T chronological 60/20/20": T, "B random contiguous 4-condition runs": B, "G regime groups (recommended)": sp_g}.items():
        print(" ##", k)
        for kk, vv in strategy_metrics(sp).items():
            print("    ", kk, vv)
    ca = runs(list(zip(C.tolist(), A.tolist())))
    print(" ## coarse (cooler,accumulator) runs:", len(ca), [e - s + 1 for s, e in ca],
          "-> min cycles to cover all 4 accumulator levels:", 4 * min(e - s + 1 for s, e in ca), f"({100 * 4 * min(e - s + 1 for s, e in ca) / N:.1f}% of data)")


def coverage_tables(sp):
    print("\nSplit composition (primary)")
    for nm in ("train", "val", "test"):
        m = sp == nm
        ng = sum(1 for g in GROUPS if split_array(PRIMARY_VAL, PRIMARY_TEST)[1][g["id"]] == nm)
        print(f"  {nm:5s} cycles={int(m.sum()):4d} ({100 * m.mean():.1f}%) groups={ng:2d} cooler={dict(sorted(Counter(C[m].tolist()).items()))} "
              f"acc={dict(sorted(Counter(A[m].tolist()).items()))} pump={dict(sorted(Counter(P[m].tolist()).items()))} "
              f"valve={dict(sorted(Counter(V[m].tolist()).items()))} stable1={int(S[m].sum())} "
              f"states={len(set(zip(C[m].tolist(), V[m].tolist(), P[m].tolist(), A[m].tolist())))}")
    for lab, (x, y) in {"cooler-acc": (C, A), "cooler-pump": (C, P), "acc-pump": (A, P)}.items():
        print(f"  pair coverage {lab}: total {len(set(zip(x.tolist(), y.tolist())))} ", {nm: len(set(zip(x[sp == nm].tolist(), y[sp == nm].tolist()))) for nm in ("train", "val", "test")})
    print("  group table:  gid start-end len type c a p split")
    gm = split_array(PRIMARY_VAL, PRIMARY_TEST)[1]
    for g in GROUPS:
        print(f"   {g['id']:2d} {g['start']:4d}-{g['end']:4d} {g['len']:3d} {g['type']} {g['c']:3d} {g.get('a', 0):3d} {g.get('p', -1):2d} {gm[g['id']]}")


def reproduce_search():
    print("\nReproducing seeded constrained search (200000 draws, seed %d)" % SEED)
    rng = np.random.default_rng(SEED)
    by = {g["id"]: g for g in GROUPS}
    lens = {g["id"]: g["len"] for g in GROUPS}
    sw_ids = [g["id"] for g in GROUPS if g["type"] == "SW"]
    tr_groups = {g["id"] for g in GROUPS if g["type"] == "SW" and g["p"] == 0 and g["len"] >= 50 and S[g["start"]:g["end"] + 1].sum() >= 11}
    cover = lambda ids: (set(by[i]["c"] for i in ids) == {3, 20, 100} and set(by[i]["a"] for i in ids) == {130, 115, 100, 90} and set(by[i]["p"] for i in ids) == {0, 1, 2})
    share_pen = lambda ids: (sum(lens[i] for i in ids) / N - 0.165) ** 2 * 100

    def bal(ids):
        pc, ac, cc = (Counter(by[i][k] for i in ids) for k in ("p", "a", "c"))
        return (sum((pc[k] - 8 / 3) ** 2 for k in (0, 1, 2)) + sum((ac[k] - 2) ** 2 for k in (130, 115, 100, 90)) + sum((cc[k] - 8 / 3) ** 2 for k in (3, 20, 100)))

    best = []
    for _ in range(200000):
        perm = rng.permutation(sw_ids)
        val, test = [int(x) for x in perm[:8]], [int(x) for x in perm[8:16]]
        if not (cover(val) and cover(test)):
            continue
        if sum(i in tr_groups for i in val) < 2 or sum(i in tr_groups for i in test) < 2:
            continue
        vs, ts = set(val), set(test)
        if any(((v + 1) in ts) or ((v - 1) in ts) for v in vs):
            continue
        hold = vs | ts
        cross = sum(1 for k in range(len(GROUPS) - 1) if (k in hold) != ((k + 1) in hold))
        best.append((share_pen(val) + share_pen(test) + bal(val) + bal(test) + 0.15 * cross, sorted(val), sorted(test), cross))
    best.sort(key=lambda x: x[0])
    print("  feasible candidates:", len(best))
    for r, (sc, v, t, cr) in enumerate(best[:3], 1):
        print(f"  rank {r}: score {sc:.3f} cross-boundaries {cr} val {v} test {t}")
    same = best[0][1] == sorted(PRIMARY_VAL) and best[0][2] == sorted(PRIMARY_TEST)
    check("search rank 1 equals embedded PRIMARY assignment", same)
    check("search ranks 2,3 equal embedded SENSITIVITY A2,A3", [(b[1], b[2]) for b in best[1:3]] == [tuple(map(sorted, SENSITIVITY[k])) for k in ("A2", "A3")])


def feature_diagnostics(sp):
    print("\nDescriptive feature diagnostics (14 physical channels; cycle means; NO models, NO performance metrics)")
    X = np.array([np.loadtxt(EXT / f"{ch}.txt", delimiter="\t", dtype=np.float64).mean(axis=1) for ch in CHANNELS]).T
    m0 = S == 0
    Z = (X - X[m0].mean(0)) / X[m0].std(0)
    blocks = [(s, e) for (s, e) in runs(list(zip(C.tolist(), V.tolist(), P.tolist(), A.tolist(), S.tolist()))) if S[s] == 0]
    rng = np.random.default_rng(SEED)
    K = 6

    def acf(order=None):
        num, den = np.zeros((K, Z.shape[1])), np.zeros(Z.shape[1])
        for bi, (s, e) in enumerate(blocks):
            r = Z[s:e + 1] - Z[s:e + 1].mean(0)
            if order is not None:
                r = r[order[bi]]
            den += (r ** 2).sum(0)
            for k in range(1, K + 1):
                num[k - 1] += (r[:-k] * r[k:]).sum(0)
        return num / den

    obs = acf()
    null = np.array([acf([rng.permutation(e - s + 1) for (s, e) in blocks]) for _ in range(300)])
    hi = np.percentile(null, 97.5, axis=0)
    print(" within-block (settled, stable=0) residual autocorrelation lags 1..6; 'exceeds' = above permutation-null 97.5th pct")
    for j, ch in enumerate(CHANNELS):
        print(f"  {ch:5s} lags exceeding null: {[k + 1 for k in range(K) if obs[k, j] > hi[k, j]]}  obs=" + " ".join(f"{obs[k, j]:+.2f}" for k in range(K)))
    use = [j for j, ch in enumerate(CHANNELS) if ch != "PS4"]
    Zs = Z[:, use]
    d_adj = np.array([np.linalg.norm(Zs[t] - Zs[t + 1]) for (s, e) in blocks for t in range(s, e)])
    med = np.median(d_adj)
    print(f" boundary adjacency: median distance (13 channels, PS4 excluded) from post-boundary cycle to nearest of previous 5 cycles,"
          f" as a multiple of the median consecutive within-block distance ({med:.3f}); offsets 0..15")
    cap = runs(list(zip(C.tolist(), A.tolist(), P.tolist())))
    btype = {"cooler": [], "acc": [], "pump": []}
    for k in range(1, len(cap)):
        b, last = cap[k][0], cap[k][0] - 1
        btype["cooler" if C[last] != C[b] else "acc" if A[last] != A[b] else "pump"].append(b)
    for t, bs in btype.items():
        ratios = [np.median([np.linalg.norm(Zs[b + off] - Zs[b - 5:b], axis=1).min() for b in bs]) / med for off in range(16)]
        print(f"  {t:6s} (n={len(bs):2d}): " + " ".join(f"{r:.1f}" for r in ratios))
    sd = X.std(0)
    print(" standardized mean difference (pooled SD of all cycles): train->val, train->test | cooler 3 vs cooler 100")
    for j, ch in enumerate(CHANNELS):
        print(f"  {ch:5s} {(X[sp == 'val', j].mean() - X[sp == 'train', j].mean()) / sd[j]:+.2f} {(X[sp == 'test', j].mean() - X[sp == 'train', j].mean()) / sd[j]:+.2f} | {(X[C == 3, j].mean() - X[C == 100, j].mean()) / sd[j]:+.2f}")
    ps4 = X[:, CHANNELS.index("PS4")] == 0
    print(" PS4 exact-zero cycle means by split:", {nm: f"{int((ps4 & (sp == nm)).sum())}/{int((sp == nm).sum())}" for nm in ("train", "val", "test")},
          "| by cooler:", {c: f"{int((ps4 & (C == c)).sum())}/{int((C == c).sum())}" for c in (3, 20, 100)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", action="store_true")
    ap.add_argument("--reproduce-search", action="store_true")
    args = ap.parse_args()
    print(f"profile.txt cycles={N}; regime groups={len(GROUPS)} {dict(Counter(g['type'] for g in GROUPS))}; (c,v,p,a) runs={len(RUN4)}; stable=1 runs={len(STABLE1_RUNS)}")
    ok = integrity_of_raw()
    r, sp = leakage_checks(PRIMARY_VAL, PRIMARY_TEST, "PRIMARY")
    ok &= r
    for k, (v, t) in SENSITIVITY.items():
        r, _ = leakage_checks(v, t, f"SENSITIVITY {k}")
        ok &= r
    compare_strategies(sp)
    coverage_tables(sp)
    if args.reproduce_search:
        reproduce_search()
    if args.features:
        feature_diagnostics(sp)
    print("\nOVERALL:", "ALL HARD CHECKS PASS" if ok else "CHECK FAILURE")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
