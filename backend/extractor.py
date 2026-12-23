"""Extractor for the 3-files-per-participant FreeStep export layout:."""
from __future__ import annotations
import re, sys, os, glob
from datetime import datetime
import numpy as np
import pandas as pd

FNAME = re.compile(r"^(\d+)_(?:(L|R)_T(\d+)|(Static))\.csv$", re.I)
CELL_MM = 5.0
CELL_CM2 = (CELL_MM / 10) ** 2
FOREFOOT = ["T1", "T 2-3-4-5", "MH1", "MH2", "MH3", "MH4", "MH5"]
MIDFOOT = ["MF M", "MF L"]
REARFOOT = ["RF M", "RF L"]


def num(s, default=np.nan):
    m = re.search(r"-?\d+(?:\.\d+)?", str(s))
    return float(m.group()) if m else default


def byte_gr(meta):
    """'1 Byte =1.18gr.' -> 1.18 (num() would wrongly return the leading 1)."""
    m = re.search(r"=\s*([\d.]+)\s*gr", meta["Reference"][0])
    return float(m.group(1)) if m else np.nan


def read_lines(path):
    with open(path, "r", encoding="latin-1") as f:
        return f.read().replace("\x00", "").splitlines()


def parse_row(line):
    """' ; ;71; ;' -> ints, blanks = 0. Trailing ';' is not a cell."""
    s = line.rstrip().rstrip(";").replace(" ", "0")
    return np.array(s.split(";"), dtype=np.int32)


def parse_grid(lines, start, n_rows):
    rows = []
    for k in range(n_rows):
        l = lines[start + k]
        if k == 0:
            l = re.sub(r"^\s*BOF", "", l)
        rows.append(parse_row(l))
    return np.vstack(rows)


def parse_header(lines):
    meta, i = {}, 0
    while not lines[i].lstrip().startswith("BOF"):
        p = lines[i].split(";")
        if p[0].strip():
            meta[p[0].strip()] = [x.strip() for x in p[1:]]
        i += 1
    return meta, i  # i = index of BOF line


def blocks_after(lines, start, stop_marker=None):
    """Split lines into blank-separated blocks of ';' cell lists."""
    blocks, cur = [], []
    for l in lines[start:]:
        if stop_marker and l.strip() == stop_marker:
            break
        if l.strip() == "":
            if cur:
                blocks.append(cur)
                cur = []
        else:
            cur.append([c.strip() for c in l.split(";")])
    if cur:
        blocks.append(cur)
    return blocks


def parse_frames(lines, start):
    """Parse one 'Left foot'/'Right foot' section starting at its marker line."""
    i = start + 1
    frames, times = [], []
    while i < len(lines) and re.match(r"^Frame \d+", lines[i].strip()):
        t = re.match(r"^Time (\d+) ms", lines[i + 1].strip())
        times.append(int(t.group(1)))
        j = i + 2
        while j < len(lines) and lines[j].strip() != "" and not lines[j].lstrip().startswith(("Frame", "Right foot")):
            j += 1
        frames.append(np.vstack([parse_row(l) for l in lines[i + 2:j]]))
        i = j
        while i < len(lines) and lines[i].strip() == "":
            i += 1
    return np.stack(frames), times, i


def geometry(m):
    rows, cols = np.where(m > 0)
    if len(rows) == 0:
        return dict(len_mm=np.nan, width_mm=np.nan, cells=0)
    return dict(len_mm=(rows.max() - rows.min() + 1) * CELL_MM,
                width_mm=(cols.max() - cols.min() + 1) * CELL_MM,
                cells=int((m > 0).sum()))


def foot_blobs(peak, target_len_mm, radius=2, min_extra_cells=5):
    """Pick the cells that belong to the walked foot."""
    occ = peak > 0
    h, w = occ.shape
    lab = np.zeros((h, w), dtype=int)
    n = 0
    for r, c in zip(*np.where(occ)):
        if lab[r, c]:
            continue
        n += 1
        lab[r, c] = n
        stack = [(r, c)]
        while stack:
            y, x = stack.pop()
            for yy in range(max(0, y - radius), min(h, y + radius + 1)):
                for xx in range(max(0, x - radius), min(w, x + radius + 1)):
                    if occ[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        stack.append((yy, xx))
    if n == 0:
        return occ, 0
    order = sorted(range(1, n + 1), key=lambda k: -peak[lab == k].sum())
    keep = [order[0]]
    rr = np.where((lab == order[0]).any(axis=1))[0]
    lo, hi = rr.min(), rr.max()
    left_out = 0
    for k in order[1:]:
        r = np.where((lab == k).any(axis=1))[0]
        nlo, nhi = min(lo, r.min()), max(hi, r.max())
        if (nhi - nlo + 1) * CELL_MM <= target_len_mm + 15:
            keep.append(k)
            lo, hi = nlo, nhi
        elif (lab == k).sum() >= min_extra_cells:
            left_out += 1
    return np.isin(lab, keep), left_out


def split_static(m):
    """Split a static grid into left/right foot blobs at the widest empty column gap."""
    occ = np.where(m.sum(axis=0) > 0)[0]
    gaps = np.diff(occ)
    k = int(gaps.argmax())
    cut_hi = occ[k + 1]
    left = np.zeros_like(m); right = np.zeros_like(m)
    left[:, :cut_hi] = m[:, :cut_hi]
    right[:, cut_hi:] = m[:, cut_hi:]
    return left, right


TOE_FRACTION = 0.18


def arch_index(m, toe_frac=TOE_FRACTION):
    """Cavanagh-Rodgers style arch index from one foot's standing pressure map:."""
    occ = m > 0
    rows = np.where(occ.any(axis=1))[0]
    if len(rows) == 0:
        return np.nan
    top, bot = rows.min(), rows.max()
    body_top = top + int(round((bot - top + 1) * toe_frac))
    fore, mid, heel = np.array_split(np.arange(body_top, bot + 1), 3)
    a = [int(occ[r].sum()) for r in (fore, mid, heel)]
    return a[1] / sum(a) if sum(a) else np.nan


def read_file(path):
    lines = read_lines(path)
    meta, bof = parse_header(lines)
    rows = int(num(meta["Rows"][0]))
    grid = parse_grid(lines, bof, rows)
    nv = next(i for i, l in enumerate(lines) if l.strip() == "Numerical values")
    return lines, meta, grid, nv


def person_info(meta):
    exam = datetime.strptime(meta["Examination date"][0], "%m/%d/%Y")
    dob = datetime.strptime(meta["Date fo Birth"][0], "%m/%d/%Y")
    age = (exam - dob).days / 365.25
    return dict(sex=meta.get("Sex", [""])[0] or np.nan, age_years=round(age, 1),
                height_cm=num(meta["Height"][0]), weight_kg=num(meta["Weight"][0]),
                shoe_size_eu=num(meta["Shoe Size"][0]), exam_date=meta["Examination date"][0])


def identity_key(meta):
    return (meta["Nominal"][0], meta["Date fo Birth"][0], meta["Height"][0], meta["Weight"][0])


def extract_walk(path, side):
    lines, meta, grid, nv = read_file(path)
    out, flags = {}, []
    left_i = next(i for i, l in enumerate(lines) if l.strip() == "Left foot")
    right_i = next(i for i, l in enumerate(lines) if l.strip() == "Right foot")
    frames, times, _ = parse_frames(lines, left_i)
    frames_r, _, _ = parse_frames(lines, right_i)
    if not np.array_equal(frames, frames_r):
        flags.append("walk_sections_differ")
    peak = frames.max(axis=0)

    blocks = blocks_after(lines, nv + 1, stop_marker="Left foot")
    summary, load, surf = {}, None, None
    for b in blocks:
        h = b[0]
        if h[0] == "" and h[1:3] == ["Left", "Right"]:
            for r in b[1:]:
                summary[r[0]] = (num(r[1]), num(r[2]))
        elif h[0].startswith("Load Distribution"):
            zones = h[1:]
            load = {r[0]: dict(zip(zones, [num(x) for x in r[1:]])) for r in b[1:]}
        elif h[0].startswith("Surface"):
            surf = {r[0]: [num(x) for x in r[1:]] for r in b[1:]}
    lens = {"Left": summary["Footprint length mm"][0], "Right": summary["Footprint length mm"][1]}
    surf_sum = {"Left": float(np.nansum(surf["Left Maximum Value"])),
                "Right": float(np.nansum(surf["Right Maximum Value"]))}

    cand = {}
    for sl in ("Left", "Right"):
        m, ex = foot_blobs(peak, lens[sl])
        gs = geometry(np.where(m, peak, 0))
        area = gs["cells"] * CELL_CM2
        if gs["cells"] and gs["len_mm"] > 0:
            mis = abs(lens[sl] - gs["len_mm"]) / gs["len_mm"] + abs(surf_sum[sl] - area) / area
        else:
            mis = float("inf")
        cand[sl] = (mis, m, ex, gs)
    slot = "Left"
    if cand["Right"][0] + 0.15 < cand["Left"][0]:
        slot = "Right"
        flags.append("used_right_table_column")
    _, mask, n_extra, g = cand[slot]
    foot_len = g["len_mm"]
    foot_area = g["cells"] * CELL_CM2
    if n_extra:
        flags.append(f"extra_contact_ignored({n_extra})")
    on_plate = (frames * mask).reshape(len(frames), -1).sum(axis=1) > 0
    t_on = [t for t, k in zip(times, on_plate) if k]
    if not g["cells"]:
        flags.append("no_pressure_found")
    else:
        if abs(lens[slot] - foot_len) > 15:
            flags.append("footprint_length_vs_grid_differs")
        if abs(surf_sum[slot] - foot_area) / foot_area > 0.25:
            flags.append("zone_area_vs_grid_differs")
    idx = 0 if slot == "Left" else 1
    ld = load[slot]
    tot = sum(ld.values())
    if abs(tot - 100) > 1.5:
        flags.append("load_not_100pct")

    p = f"{side}_"
    out.update({
        p + "trial": int(FNAME.match(os.path.basename(path)).group(3)),
        p + "table_slot": slot,
        p + "n_frames": int(on_plate.sum()),
        p + "stance_ms": (t_on[-1] - t_on[0]) if t_on else np.nan,
        p + "byte_to_gr": byte_gr(meta),
        p + "footprint_length_mm": lens[slot],
        p + "grid_length_mm": g["len_mm"],
        p + "grid_width_mm": g["width_mm"],
        p + "contact_area_cm2": g["cells"] * CELL_CM2,
        p + "delta_cof_mm": summary["Delta CoF mm"][idx],
        p + "global_cof_idx": summary["Global CoF index"][idx],
        p + "start_cof_idx": summary["Start CoF index"][idx],
        p + "end_cof_idx": summary["End CoF index"][idx],
        p + "forefoot_load_pct": sum(ld[z] for z in FOREFOOT),
        p + "midfoot_load_pct": sum(ld[z] for z in MIDFOOT),
        p + "rearfoot_load_pct": sum(ld[z] for z in REARFOOT),
    })
    return out, flags, meta


def extract_static(path):
    lines, meta, grid, nv = read_file(path)
    flags, out = [], {}
    blocks = blocks_after(lines, nv + 1)
    fs = {}
    for b in blocks:
        if b[0][0] == "" and b[0][1:3] == ["Left", "Right"]:
            ratio_n = 0
            for r in b[1:]:
                lab = r[0]
                if lab.startswith("Podalic angle"): k = "podalic_angle_deg"
                elif lab.startswith("Podalic axis"): k = "podalic_axis_deg"
                elif lab.startswith("Forefoot surface"): k = "forefoot_area_cm2"
                elif lab.startswith("Forefoot Load"): k = "forefoot_load_pct"
                elif lab.startswith("Rearfoot Area"): k = "rearfoot_area_cm2"
                elif lab.startswith("Rearfoot Load"): k = "rearfoot_load_pct"
                elif lab.startswith("Superficie"): k = "total_area_cm2"
                elif lab.startswith("Carico"): k = "total_load_pct"
                elif lab.startswith("Rapporto"):
                    ratio_n += 1; k = "forefoot_RA_pct" if ratio_n == 1 else "rearfoot_RA_pct"
                else: continue
                fs[k] = (num(r[1]), num(r[2]))
        else:
            for r in b:
                if r[0].startswith("Misalignment L-R"): out["S_misalignment_LR_deg"] = num(r[1])
                if r[0].startswith("Misalignment C"): out["S_misalignment_C_cm"] = num(r[1])
    left, right = split_static(grid)
    total = grid.sum()
    own = {"L": dict(area=(left > 0).sum() * CELL_CM2, load=100 * left.sum() / total, **geometry(left)),
           "R": dict(area=(right > 0).sum() * CELL_CM2, load=100 * right.sum() / total, **geometry(right))}
    for s, i in (("L", 0), ("R", 1)):
        out[f"S_{s}_total_area_cm2_fs"] = fs["total_area_cm2"][i]
        out[f"S_{s}_total_load_pct_fs"] = fs["total_load_pct"][i]
        out[f"S_{s}_forefoot_load_pct_fs"] = fs["forefoot_load_pct"][i]
        out[f"S_{s}_rearfoot_load_pct_fs"] = fs["rearfoot_load_pct"][i]
        out[f"S_{s}_podalic_angle_deg"] = fs["podalic_angle_deg"][i]
        out[f"S_{s}_grid_length_mm"] = own[s]["len_mm"]
        out[f"S_{s}_grid_width_mm"] = own[s]["width_mm"]
        out[f"S_{s}_grid_area_cm2"] = own[s]["area"]
        out[f"S_{s}_grid_load_pct"] = own[s]["load"]
        out[f"S_{s}_arch_index"] = arch_index(left if s == "L" else right)
        if abs(own[s]["load"] - fs["total_load_pct"][i]) > 5:
            flags.append(f"static_{s}_load_vs_fs_differs")
    out["S_byte_to_gr"] = byte_gr(meta)
    return out, flags, meta


def scan_folder(folder):
    """Find every recognisable participant CSV under `folder` -> {pid: {"L": [...], "R": [...], "S": [...]}}."""
    groups = {}
    for f in sorted(glob.glob(os.path.join(folder, "**", "*.csv"), recursive=True)):
        if os.path.basename(f) in ("participants.csv", "timelines.csv", "labels.csv"):
            continue  # don't read our own output
        m = FNAME.match(os.path.basename(f))
        if not m:
            continue
        pid = int(m.group(1))
        kind = "S" if m.group(4) else m.group(2).upper()
        groups.setdefault(pid, {}).setdefault(kind, []).append(f)
    return groups


def participant_row(pid, g):
    """Build one participant's table row from their files g = {"L": [path], "R": [path], "S": [path]}."""
    row, flags, ident, info = {"participant_id": pid}, [], set(), None
    for kind in ("L", "R", "S"):
        files = g.get(kind, [])
        row[f"n_files_{kind}"] = len(files)
        if len(files) != 1:
            flags.append(f"{kind}_files={len(files)}")
            continue
        try:
            if kind == "S":
                r, fl, meta = extract_static(files[0])
            else:
                r, fl, meta = extract_walk(files[0], kind)
        except Exception as e:
            flags.append(f"{kind}_parse_error:{type(e).__name__}:{e}")
            continue
        row.update(r); flags += [f"{kind}:{x}" for x in fl]
        ident.add(identity_key(meta))
        info = info or person_info(meta)
    if len(ident) > 1:
        flags.append("header_identity_differs_between_files")
    if info:
        row.update(info)
        if info["age_years"] < 18:
            flags.append("under_18_check_eligibility")
        row["bmi"] = round(info["weight_kg"] / (info["height_cm"] / 100) ** 2, 1)
    row["flags"] = ";".join(flags)
    return row


def pressure_timeline(path):
    """Total pressure on the main foot in every frame of a walking pass -> (time_ms list, load_pct list)."""
    lines, meta, grid, nv = read_file(path)
    li = next(i for i, l in enumerate(lines) if l.strip() == "Left foot")
    frames, times, _ = parse_frames(lines, li)
    mask, _ = foot_blobs(frames.max(axis=0), 300)
    tot = np.array([float(f[mask].sum()) for f in frames])
    on = np.where(tot > 0)[0]
    if len(on) == 0:
        return [], []
    on = np.arange(on.min(), on.max() + 1)
    t = np.array(times)[on]
    return (t - t[0]).tolist(), (100 * tot[on] / tot[on].max()).round(1).tolist()


TIMELINE_COLS = ["participant_id", "side", "t_ms", "load_pct"]


def timeline_rows(pid, g):
    rows = []
    for side in ("L", "R"):
        files = g.get(side, [])
        if len(files) != 1:
            continue
        try:
            t, v = pressure_timeline(files[0])
        except Exception:
            continue
        rows += [(pid, side, a, b) for a, b in zip(t, v)]
    return rows


FRONT_COLS = ["participant_id", "sex", "age_years", "height_cm", "weight_kg", "bmi", "shoe_size_eu", "exam_date"]


def main(folder, out_csv, expected_missing=()):
    groups = scan_folder(folder)
    rows = [participant_row(pid, groups[pid]) for pid in sorted(groups)]

    tl = [r for pid in sorted(groups) for r in timeline_rows(pid, groups[pid])]
    tl_csv = os.path.join(os.path.dirname(os.path.abspath(out_csv)), "timelines.csv")
    pd.DataFrame(tl, columns=TIMELINE_COLS).to_csv(tl_csv, index=False)
    print(f"pressure timelines -> {tl_csv}")

    df = pd.DataFrame(rows)
    df = df[FRONT_COLS + [c for c in df.columns if c not in FRONT_COLS]]
    df.to_csv(out_csv, index=False)
    static_cols = FRONT_COLS + [c for c in df.columns if c == "n_files_S" or c.startswith("S_")]
    static_csv = os.path.join(os.path.dirname(os.path.abspath(out_csv)), "participants_static.csv")
    df[static_cols].to_csv(static_csv, index=False)
    print(f"static-only table -> {static_csv}")

    ids = set(df.participant_id)
    print(f"{len(df)} participants -> {out_csv}")
    if ids:
        full = set(range(1, max(ids) + 1))
        gaps = sorted(full - ids)
        unexpected = [i for i in gaps if i not in expected_missing]
        print("ID gaps:", gaps, "| unexpected:", unexpected)
    def needs_review(f):
        return [x for x in f.split(";") if x and "extra_contact_ignored" not in x]
    review = [(int(r["participant_id"]), needs_review(r["flags"])) for _, r in df.iterrows()]
    review = [(i, f) for i, f in review if f]
    notes = int(df["flags"].str.contains("extra_contact_ignored").sum())
    print(f"{len(review)} participants NEED REVIEW, {notes} have an informational note "
          f"(another footprint on the plate, ignored)")
    for i, f in review:
        print(f"  {i}: {';'.join(f)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    exp = ()
    if "--expected-missing" in a:
        k = a.index("--expected-missing")
        exp = tuple(int(x) for x in a[k + 1].split(","))
        del a[k:k + 2]
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    folder = a[0] if len(a) > 0 else here
    out_csv = a[1] if len(a) > 1 else os.path.join(here, "participants.csv")
    if not exp:
        exp = (4, 28)
    main(folder, out_csv, exp)
