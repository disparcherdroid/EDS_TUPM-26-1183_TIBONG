from pathlib import Path
import os
import sqlite3
import xml.etree.ElementTree as ET
from functools import wraps

import numpy as np
import pandas as pd
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
# Set FLASK_SECRET_KEY in your environment for real deployments; fallback is for local dev only.
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-before-production")

XML_FILE = Path(__file__).resolve().parent / "data" / "Water Chemistry Field Trials.xml"
DB_PATH = "aqu04.db"


# ==============================================================================
# 1. SQL DATABASE LAYER (Schema, Connection, & Audit Logging)
# What it does: Connects to SQLite (`aqu04.db`) and stores user accounts and
# analysis run logs using parameterized `?` queries to prevent SQL injection.
# ==============================================================================
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'viewer',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                source_file TEXT NOT NULL,
                valid_pairs INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.commit()


def log_analysis_run(user_id: int, source_file: str, valid_pairs: int):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO analysis_runs (user_id, source_file, valid_pairs) VALUES (?, ?, ?)",
            (user_id, source_file, valid_pairs),
        )
        conn.commit()


# ==============================================================================
# 2. PASSWORD HASHING LAYER (Salted Hashing & Safe Verification)
# What it does: Hashes passwords with a random salt on signup and verifies
# passwords against stored hashes on login—raw passwords are never saved.
# ==============================================================================
def hash_password(raw_password: str) -> str:
    return generate_password_hash(raw_password)


def verify_password(password_hash: str, raw_password: str) -> bool:
    return check_password_hash(password_hash, raw_password)


# ==============================================================================
# 3. AUTHENTICATION & SESSION LAYER (Account Creation, Login, & Route Guard)
# What it does: Registers users, authenticates logins, tracks `user_id` in the
# Flask session, and protects the dashboard with `@login_required`.
# ==============================================================================
def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to view the AQU-04 dashboard.")
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def create_user(username: str, raw_password: str, role: str = "viewer") -> tuple[bool, str]:
    clean_user = username.strip().lower()
    if len(clean_user) < 3 or len(raw_password) < 8:
        return False, "Username must be at least 3 chars and password at least 8 chars."

    pw_hash = hash_password(raw_password)
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (clean_user, pw_hash, role),
            )
            conn.commit()
        return True, "Account created. You can log in now."
    except sqlite3.IntegrityError:
        return False, "That username already exists."


def authenticate_user(username: str, raw_password: str):
    clean_user = username.strip().lower()
    with get_db() as conn:
        user = conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (clean_user,),
        ).fetchone()

    if user and verify_password(user["password_hash"], raw_password):
        return user
    return None


# ==============================================================================
# 4. AQU-04 DATA ANALYSIS LAYER (XML Parsing, Cleaning, & Summary Metrics)
# What it does: Loads `Water Chemistry Field Trials.xml`, treats `"NM"` as
# `NaN`, pairs observations by day order within each system block, and
# calculates concentration change and percent reduction.
# ==============================================================================
def load_and_analyze():
    tree = ET.parse(XML_FILE)
    root = tree.getroot()
    rows = [
        {child.tag: (child.text.strip() if child.text else None) for child in elem}
        for elem in root.findall("RAS_Parasite-S_Field")
    ]
    df = pd.DataFrame(rows)
    for col in ["VARIABLE4", "VARIABLE5", "VARIABLE6", "VARIABLE7", "VARIABLE8", "VARIABLE9", "VARIABLE10"]:
        df[col] = pd.to_numeric(df[col].replace("NM", np.nan), errors="coerce")

    systems = [
        ("1", "Warmwater RAS (~19.6 °C)", "Warmwater", "Inflow", "Outflow"),
        ("2", "Coldwater RAS (~11.3 °C)", "Coldwater", "Before Biofilter", "After Biofilter"),
    ]

    summary_rows = []
    pair_rows = []
    total_valid_pairs = 0

    for sys_code, sys_label, short_label, in_loc, out_loc in systems:
        sub = df[df["VARIABLE2"] == sys_code]
        in_df = sub[sub["VARIABLE3"] == in_loc].reset_index(drop=True)
        out_df = sub[sub["VARIABLE3"] == out_loc].reset_index(drop=True)
        n_pairs = min(len(in_df), len(out_df))
        in_df, out_df = in_df.iloc[:n_pairs], out_df.iloc[:n_pairs]

        for col, name in [("VARIABLE7", "TAN"), ("VARIABLE9", "Nitrite")]:
            c_in, c_out = in_df[col], out_df[col]
            valid = c_in.notna() & c_out.notna()
            if name == "TAN":
                total_valid_pairs += int(valid.sum())
            delta = c_in[valid] - c_out[valid]
            pct_mask = valid & (c_in > 0)
            pct_red = ((c_in[pct_mask] - c_out[pct_mask]) / c_in[pct_mask]) * 100.0

            summary_rows.append(
                {
                    "System": sys_label,
                    "Variable": name,
                    "Delta_n": int(valid.sum()),
                    "Delta_Mean": float(delta.mean()),
                    "Delta_Median": float(delta.median()),
                    "Delta_SD": float(delta.std(ddof=1)),
                    "Delta_Min": float(delta.min()),
                    "Delta_Max": float(delta.max()),
                    "Pct_n": int(pct_mask.sum()),
                    "Pct_Mean": float(pct_red.mean()),
                    "Pct_Median": float(pct_red.median()),
                    "Pct_SD": float(pct_red.std(ddof=1)),
                    "Pct_Min": float(pct_red.min()),
                    "Pct_Max": float(pct_red.max()),
                }
            )

        for i in range(n_pairs):
            t_in, t_out = in_df.loc[i, "VARIABLE7"], out_df.loc[i, "VARIABLE7"]
            n_in, n_out = in_df.loc[i, "VARIABLE9"], out_df.loc[i, "VARIABLE9"]

            def fmt_num(val, decimals=4):
                return "NM" if pd.isna(val) else f"{val:.{decimals}f}"

            def fmt_delta(a, b):
                return "NM" if (pd.isna(a) or pd.isna(b)) else f"{(a - b):+.4f}"

            def fmt_pct(a, b):
                if pd.isna(a) or pd.isna(b):
                    return "NM"
                if a == 0:
                    return "N/A (0 in)"
                return f"{((a - b) / a) * 100.0:+.2f}%"

            pair_rows.append(
                {
                    "System_Short": short_label,
                    "Day_Order": i + 1,
                    "In_Date": in_df.loc[i, "VARIABLE1"],
                    "Out_Date": out_df.loc[i, "VARIABLE1"],
                    "TAN_In": fmt_num(t_in, 4),
                    "TAN_Out": fmt_num(t_out, 4),
                    "TAN_Delta": fmt_delta(t_in, t_out),
                    "TAN_Pct": fmt_pct(t_in, t_out),
                    "NO2_In": fmt_num(n_in, 2),
                    "NO2_Out": fmt_num(n_out, 2),
                    "NO2_Delta": fmt_delta(n_in, n_out),
                    "NO2_Pct": fmt_pct(n_in, n_out),
                }
            )

    return summary_rows, pair_rows, total_valid_pairs


# ==============================================================================
# 5. ROUTES (Authentication Endpoints + Protected Dashboard)
# ==============================================================================
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        ok, msg = create_user(request.form.get("username", ""), request.form.get("password", ""))
        flash(msg)
        if ok:
            return redirect(url_for("login"))
    return render_template("auth.html", mode_title="Create Account", submit_label="Register", is_login=False)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = authenticate_user(request.form.get("username", ""), request.form.get("password", ""))
        if user:
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            next_url = request.args.get("next") or url_for("index")
            return redirect(next_url)
        flash("Invalid username or password.")
    return render_template("auth.html", mode_title="Log In", submit_label="Log In", is_login=True)


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.")
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    summary, pairs, valid_pairs = load_and_analyze()
    log_analysis_run(session["user_id"], str(XML_FILE), valid_pairs)
    return render_template(
        "dashboard.html",
        username=session.get("username", "user"),
        summary=summary,
        pairs=pairs,
        chart_delta=[round(r["Delta_Mean"], 4) for r in summary],
        chart_pct_mean=[round(r["Pct_Mean"], 2) for r in summary],
        chart_pct_median=[round(r["Pct_Median"], 2) for r in summary],
    )
from flask import send_from_directory

@app.route("/outputs/animations/<path:filename>")
def serve_animation(filename):
    # Replace with your app's actual login guard if different
    if "username" not in session:
        return redirect(url_for("login"))
    allowed = {"anim_step_progression.html", "anim_cumulative_mean.html"}
    if filename not in allowed:
        return "Not found", 404
    return send_from_directory("outputs/animations", filename)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)