# AQU-04: Nitrogen Removal & Biofilter Analysis Under Formalin Administration

Web application and analytical pipeline evaluating total ammonia nitrogen ($\text{TAN}$) and nitrite ($\text{NO}_2^--\text{N}$) removal across warmwater ($\approx 19.6\ ^\circ\text{C}$) and coldwater ($\approx 11.3\ ^\circ\text{C}$) recirculating aquaculture systems (RAS) during formalin (Parasite-S®) field trials.

**Author:** Kylle C. Tibong (`kylle.tibong@tup.edu.ph`)  
**Institution:** Technological University of the Philippines – Manila

## Data Source
- **Dataset:** U.S. Geological Survey (USGS) ScienceBase Data Release — *Water Chemistry Field Trials — RAS Parasite-S® Field Dataset* (`doi:10.5066/F7R78CDT`)
- **Source File:** `Water Chemistry Field Trials.xml` (`RAS_Parasite-S_Field` records)

## Key Analytical Rules
- **Sequential Pairing:** Inlet and outlet observations are paired chronologically by day order within each system block ($N = 37$ initial pairs).
- **Strict `"NM"` Handling:** `"NM"` (Not Measured) entries are parsed as `NaN` and excluded from paired calculations, yielding $n = 35$ valid pairs ($17$ warmwater, $18$ coldwater).
- **Zero-Inflow Rule:** Pairs with $C_{\text{in}} = 0.0000\text{ mg/L}$ are retained in absolute concentration change ($\Delta C = C_{\text{in}} - C_{\text{out}}$, $n = 35$) and excluded from percent reduction ($n = 32$) to avoid division by zero.
- **Concentration-Only Scope:** Volumetric flow rates ($Q$) are not included in the public dataset; metrics reflect concentration changes rather than mass-loading rates.

## Repository Contents
- `app.py` — Flask application with user registration, login authentication, SQLite persistence (`aqu04.db`), and the AQU-04 dashboard (`/`).
- `aqu04_biofilter_analysis.py` — Data extraction, pairing, and statistical calculation script.
- `templates/` — Jinja2 HTML templates (`auth.html`, `dashboard.html`).
- `AQU04_Paired_Observations.csv` — Day-order paired water chemistry dataset.
- `AQU04_Nitrogen_Removal_Analysis.xlsx` — Summary statistics workbook.
- `aqu04_biofilter_chart.png` — Statistical visualization of $\Delta C$ and percent reduction across warmwater and coldwater systems.
- `AQU04_IEEE_Technical_Paper.*` — Finalized IEEE-formatted technical paper.

## Setup & Run
1. Install dependencies:
   ```bash
   pip install flask pandas numpy openpyxl