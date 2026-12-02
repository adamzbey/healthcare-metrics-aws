"""
Step 2 - Initial data analysis (pandas / NumPy / matplotlib).

For each source CSV in a folder: row and column counts, missing values, duplicates on the business key,
numeric outliers (IQR rule) and a missing-values chart. Also checks the join keys between files.

  python analysis/initial_data_analysis.py <folder with CSVs> <output folder>

Writes <output>/data_profile.md plus PNG charts. Run it on the real downloaded files.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

KEYS = {
    "PBJ_Daily_Nurse_Staffing": ["PROVNUM", "WorkDate"],
    "NH_ProviderInfo": ["CMS Certification Number (CCN)"],
    "FY_2024_SNF_VBP_Facility_Performance": ["CMS Certification Number (CCN)"],
    "NH_StateUSAverages": ["State or Nation"],
    "NH_QualityMsr_Claims": ["CMS Certification Number (CCN)", "Measure Code"],
}
BLUE = "#257de0"


def key_for(name):
    return next((v for k, v in KEYS.items() if name.startswith(k)), None)


def profile(path, out):
    name = os.path.basename(path).replace(".csv", "")
    df = pd.read_csv(path, dtype=str, encoding="latin-1", low_memory=False)
    lines = [f"### {name}", f"- **{len(df):,} rows x {df.shape[1]} columns**"]
    miss = df.isna().mean().sort_values(ascending=False)
    miss = miss[miss > 0]
    lines.append(f"- Columns with any missing values: {len(miss)} of {df.shape[1]}")
    if len(miss):
        top = ", ".join(f"`{c}` {v:.0%}" for c, v in miss.head(8).items())
        lines.append(f"- Most-missing: {top}")
        fig, ax = plt.subplots(figsize=(8, max(2, 0.28 * min(len(miss), 25))))
        m = miss.head(25)[::-1]
        ax.barh([c[:55] for c in m.index], m.values * 100, color=BLUE, height=0.6)
        ax.set_xlabel("% of rows missing"); ax.set_xlim(0, 100); ax.set_title(f"Missing values - {name}", loc="left", fontsize=11)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
        fig.tight_layout(); png = f"missing_{name}.png"; fig.savefig(os.path.join(out, png), dpi=110); plt.close(fig)
        lines.append(f"- Chart: `{png}`")
    key = key_for(name)
    if key and all(k in df.columns for k in key):
        d = df.duplicated(subset=key).sum()
        lines.append(f"- Duplicates on business key {key}: **{d:,}**")
    lines.append(f"- Fully duplicated rows: {df.duplicated().sum():,}")
    num = df.apply(lambda s: pd.to_numeric(s.str.replace(",", ""), errors="coerce"))
    numeric = [c for c in df.columns if num[c].notna().mean() > 0.9 and num[c].nunique() > 10 and "CCN" not in c and "ZIP" not in c and c not in ("PROVNUM", "WorkDate", "COUNTY_FIPS")]
    rows = []
    for c in numeric[:40]:
        v = num[c].dropna(); q1, q3 = np.percentile(v, [25, 75]); iqr = q3 - q1
        out_n = ((v < q1 - 3 * iqr) | (v > q3 + 3 * iqr)).sum()
        rows.append((c, v.min(), v.median(), v.max(), out_n, (v < 0).sum()))
    if rows:
        lines.append("\n| numeric column | min | median | max | extreme outliers (3xIQR) | negatives |\n|---|---|---|---|---|---|")
        lines += [f"| {c} | {a:,.2f} | {b:,.2f} | {m:,.2f} | {o:,} | {n:,} |" for c, a, b, m, o, n in rows]
    return name, df, "\n".join(lines) + "\n"


def main(src, out):
    os.makedirs(out, exist_ok=True)
    frames, sections = {}, []
    for f in sorted(os.listdir(src)):
        if f.endswith(".csv"):
            n, df, md = profile(os.path.join(src, f), out); frames[n] = df; sections.append(md)
    joins = ["## Join keys", "All facility files join on the 6-character CMS Certification Number (CCN). "
             "PBJ calls it `PROVNUM` and some rows lose the leading zero, so it is left-padded to 6 characters before joining."]
    p = next((v for k, v in frames.items() if k.startswith("NH_ProviderInfo")), None)
    for k, v in frames.items():
        if p is None or k.startswith("NH_ProviderInfo"):
            continue
        col = "PROVNUM" if "PROVNUM" in v.columns else ("CMS Certification Number (CCN)" if "CMS Certification Number (CCN)" in v.columns else None)
        if col:
            ids = set(v[col].str.strip().str.zfill(6)); base = set(p["CMS Certification Number (CCN)"])
            joins.append(f"- {k}: {len(ids):,} facilities, {len(ids & base):,} ({len(ids & base)/len(ids):.0%}) match Provider Info")
    with open(os.path.join(out, "data_profile.md"), "w") as fh:
        fh.write("# Initial data analysis\n\n" + "\n".join(joins) + "\n\n## Per-file profile\n\n" + "\n".join(sections))
    print(f"wrote {out}/data_profile.md")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
