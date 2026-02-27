# PyPSA Interactive Dashboard (Starter)

This starter webapp uses **PyPSA + Streamlit** to explore power-system networks interactively.

Region choice: **Europe (recommended)** by default, because PyPSA commonly ships example networks in this ecosystem (for example SciGRID Germany / AC-DC demo variants depending on your installed PyPSA version).

## Features in this starter
- Built-in demo-network loading from `pypsa.examples` (with fallbacks)
- Upload your own PyPSA `.nc` network file
- Headline KPIs: buses, lines, generators, loads, snapshots
- Generation mix by carrier
- Dispatch time-series by carrier
- Bus layout scatter (if coordinates are present)
- Snapshot-level generation/load diagnostics
- Raw table browser for core components

## Quick start
```bash
cd /Users/beckedwards/Documents/Codex/PyPSA\ Tests/pypsa_dashboard
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Good next steps
- Add an OPF/LOPF run button and scenario controls (fuel prices, CO2 cap, demand scaling)
- Add N-1 style line loading stress checks and alerts
- Add map layers (country boundaries, regional zones)
- Save/restore scenario runs and comparisons
- Add authentication + deployment target (Streamlit Cloud, Render, or container)
