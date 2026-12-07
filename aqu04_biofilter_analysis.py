# [CLEANING AND CALCULATION]
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

# load raw xml and pray the schema doesn't randomly change tags halfway down
tree = ET.parse("Water Chemistry Field Trials.xml")
root = tree.getroot()

# flatten each <RAS_Parasite-S_Field> record into a dict so pandas doesn't choke on nested weirdness
rows = [
    {child.tag: (child.text.strip() if child.text else None) for child in elem}
    for elem in root.findall("RAS_Parasite-S_Field")
]
df = pd.DataFrame(rows)

# "NM" = Not Measured. NEVER turn this into 0 unless we want fake 100% biofilter miracles
num_cols = [
    "VARIABLE4",
    "VARIABLE5",
    "VARIABLE6",
    "VARIABLE7",
    "VARIABLE8",
    "VARIABLE9",
    "VARIABLE10",
]
for c in num_cols:
    df[c] = pd.to_numeric(df[c].replace("NM", np.nan), errors="coerce")


def analyze_system(sys_code, sys_label, in_loc, out_loc):
    # filter down to one temperature system first so warmwater and coldwater blocks never cross-contaminate
    sub = df[df["VARIABLE2"] == sys_code]

    # dates are stacked in blocks rather than sitting side-by-side per day,
    # so we pair sequentially by day index inside each block and explicitly flag that assumption
    in_df = sub[sub["VARIABLE3"] == in_loc].reset_index(drop=True)
    out_df = sub[sub["VARIABLE3"] == out_loc].reset_index(drop=True)
    n_pairs = min(len(in_df), len(out_df))
    in_df, out_df = in_df.iloc[:n_pairs], out_df.iloc[:n_pairs]

    results = []
    # VARIABLE7 = TAN (inferred), VARIABLE9 = Nitrite (inferred); no flow rate in file so concentration-only
    for col, name in [("VARIABLE7", "TAN"), ("VARIABLE9", "Nitrite")]:
        c_in, c_out = in_df[col], out_df[col]

        # both sides have to actually exist to compute a valid paired change
        valid = c_in.notna() & c_out.notna()
        delta = c_in[valid] - c_out[valid]

        # division by zero guard: if inflow is 0, percent reduction blows up to NaN/inf, so drop from % tier only
        pct_mask = valid & (c_in > 0)
        pct_red = ((c_in[pct_mask] - c_out[pct_mask]) / c_in[pct_mask]) * 100.0

        results.append({
            "System": sys_label,
            "Variable": name,
            "Delta_n": int(valid.sum()),
            "Delta_Mean": delta.mean(),
            "Delta_Median": delta.median(),
            "Delta_SD": delta.std(ddof=1),
            "Delta_Min": delta.min(),
            "Delta_Max": delta.max(),
            "Pct_n": int(pct_mask.sum()),
            "Pct_Mean": pct_red.mean(),
            "Pct_Median": pct_red.median(),
            "Pct_SD": pct_red.std(ddof=1),
            "Pct_Min": pct_red.min(),
            "Pct_Max": pct_red.max(),
        })
    return pd.DataFrame(results)


# system 1 = warmwater (~19.6 C), system 2 = coldwater (~11.3 C)
summary = pd.concat([
    analyze_system("1", "Warmwater RAS (~19.6 °C)", "Inflow", "Outflow"),
    analyze_system("2", "Coldwater RAS (~11.3 °C)", "Before Biofilter", "After Biofilter"),
], ignore_index=True)

print(summary.round(4).to_string(index=False))