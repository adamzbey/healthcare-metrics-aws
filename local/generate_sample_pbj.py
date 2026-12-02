"""
Generate a SAMPLE PBJ daily nurse staffing file for local testing.

Why this exists: the real master file (PBJ_Daily_Nurse_Staffing_Q2_2024.csv, 220 MB) is only
reachable from inside AWS (the Lambda downloads it). To test the pipeline on a laptop we build a
file with the exact same 33 columns, using REAL facility ids, names and locations from
NH_ProviderInfo and staffing levels calibrated to each facility's REAL reported hours per
resident per day. The numbers are realistic but invented. Never report them as findings.

It also plants known data-quality problems so the cleaning rules can be tested:
duplicate facility-days, negative hours, missing census, zero census and extreme outliers.

Usage: python local/generate_sample_pbj.py <NH_ProviderInfo.csv> <out.csv> [fraction=0.25] [seed=7]
"""
import sys

import numpy as np
import pandas as pd

ROLES = ["RNDON", "RNadmin", "RN", "LPNadmin", "LPN", "CNA", "NAtrn", "MedAide"]


def main(provider_csv: str, out_csv: str, fraction: float = 0.25, seed: int = 7) -> None:
    rng = np.random.default_rng(seed)
    p = pd.read_csv(provider_csv, dtype=str)
    num = lambda c: pd.to_numeric(p[c], errors="coerce")
    p = p.assign(
        res=num("Average Number of Residents per Day"),
        rn=num("Reported RN Staffing Hours per Resident per Day"),
        lpn=num("Reported LPN Staffing Hours per Resident per Day"),
        aide=num("Reported Nurse Aide Staffing Hours per Resident per Day"),
        wk=num("Total number of nurse staff hours per resident per day on the weekend"),
        tot=num("Reported Total Nurse Staffing Hours per Resident per Day"),
    ).dropna(subset=["res", "rn", "lpn", "aide"])
    p = p.sample(frac=fraction, random_state=seed)
    dates = pd.date_range("2024-04-01", "2024-06-30", freq="D")
    weekend = dates.day_of_week >= 5

    frames = []
    for _, f in p.iterrows():
        n = len(dates)
        census = np.maximum(0, np.round(f.res * (1 + 0.04 * rng.standard_normal(n)) + np.linspace(0, rng.normal(0, 2), n))).astype(int)
        wk_factor = np.where(weekend, (f.wk / f.tot) if f.tot and f.wk else 0.88, 1.0)
        ctr_share = rng.beta(1.2, 12)  # most homes use little agency staff, a few use a lot
        row = {
            "PROVNUM": f["CMS Certification Number (CCN)"].lstrip("0") if rng.random() < 0.3 else f["CMS Certification Number (CCN)"],
            "PROVNAME": f["Provider Name"], "CITY": f["City/Town"], "STATE": f["State"],
            "COUNTY_NAME": f["County/Parish"], "COUNTY_FIPS": str(int(rng.integers(1, 200))),
            "CY_Qtr": "2024Q2", "WorkDate": dates.strftime("%Y%m%d"), "MDScensus": census,
        }
        split = {"RNDON": 8 / 24 / max(f.res, 1), "RNadmin": 0.12 * f.rn, "RN": None,
                 "LPNadmin": 0.05 * f.lpn, "LPN": None, "CNA": 0.9 * f.aide, "NAtrn": 0.04 * f.aide, "MedAide": None}
        split["RN"] = max(f.rn - split["RNDON"] - split["RNadmin"], 0)
        split["LPN"] = f.lpn - split["LPNadmin"]
        split["MedAide"] = f.aide - split["CNA"] - split["NAtrn"]
        for r in ROLES:
            if r == "RNDON":
                hrs = np.where(weekend, 0.0, 8.0)
            else:
                hrs = np.maximum(0, split[r] * census * wk_factor * (1 + 0.08 * rng.standard_normal(n)))
            if r in ("RNadmin", "LPNadmin") :
                hrs = np.where(weekend, 0.0, hrs)
            ctr = np.round(hrs * (ctr_share if r not in ("RNDON", "RNadmin", "LPNadmin") else 0), 2)
            hrs = np.round(hrs, 2)
            row[f"Hrs_{r}"] = hrs
            row[f"Hrs_{r}_emp"] = np.round(hrs - ctr, 2)
            row[f"Hrs_{r}_ctr"] = ctr
        frames.append(pd.DataFrame(row))

    df = pd.concat(frames, ignore_index=True)
    # ---- plant data-quality problems (counts are small and known) ----
    dup = df.sample(25, random_state=1)
    neg = df.sample(5, random_state=2).index
    df.loc[neg, "Hrs_CNA"] = -df.loc[neg, "Hrs_CNA"]
    miss = df.sample(8, random_state=3).index
    df.loc[miss, "MDScensus"] = np.nan
    zero = df.sample(10, random_state=4).index
    df.loc[zero, "MDScensus"] = 0
    out = df.sample(3, random_state=5).index
    df.loc[out, "MDScensus"] = 1
    df = pd.concat([df, dup], ignore_index=True)
    df["MDScensus"] = df["MDScensus"].astype("Int64")
    df.to_csv(out_csv, index=False, encoding="latin-1")
    print(f"wrote {len(df):,} rows for {p.shape[0]:,} facilities -> {out_csv}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], float(a[2]) if len(a) > 2 else 0.25, int(a[3]) if len(a) > 3 else 7)
