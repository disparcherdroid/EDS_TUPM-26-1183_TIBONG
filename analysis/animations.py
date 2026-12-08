from pathlib import Path
import pandas as pd
import plotly.express as px

root = Path(__file__).resolve().parent.parent
csv_path = root / "outputs" / "AQU04_Paired_Observations.csv"
out_dir = root / "outputs" / "animations"
out_dir.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(csv_path)
num_cols = df.select_dtypes(include="number").columns.tolist()
y_col = num_cols[0] if num_cols else df.columns[-1]
group_col = "system" if "system" in df.columns else df.columns[0]

df = df.reset_index(drop=True)
df["step"] = df.index + 1

fig1 = px.bar(
    df,
    x=group_col,
    y=y_col,
    animation_frame="step",
    title=f"AQU-04 Step Progression ({y_col})",
    range_y=[0, max(df[y_col].max() * 1.15, 1)],
)
fig1.write_html(
    str(out_dir / "anim_step_progression.html"), include_plotlyjs="cdn"
)

df["cumulative_mean"] = df[y_col].expanding().mean()
fig2 = px.line(
    df,
    x="step",
    y="cumulative_mean",
    color=group_col if df[group_col].nunique() <= 6 else None,
    title=f"AQU-04 Cumulative Mean ({y_col})",
)
frames = [
    {
        "name": str(k),
        "data": [
            {"x": df.iloc[:k]["step"], "y": df.iloc[:k]["cumulative_mean"]}
        ],
    }
    for k in range(1, len(df) + 1)
]
fig2.frames = frames
fig2.update_layout(
    updatemenus=[{
        "type": "buttons",
        "buttons": [
            {
                "label": "Play",
                "method": "animate",
                "args": [
                    None,
                    {"frame": {"duration": 200, "redraw": True}, "fromcurrent": True},
                ],
            },
            {
                "label": "Pause",
                "method": "animate",
                "args": [
                    [None],
                    {
                        "frame": {"duration": 0, "redraw": False},
                        "mode": "immediate",
                    },
                ],
            },
        ],
    }]
)
fig2.write_html(
    str(out_dir / "anim_cumulative_mean.html"), include_plotlyjs="cdn"
)

print("DONE")