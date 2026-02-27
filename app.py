import tempfile
from typing import Callable, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import pypsa
import streamlit as st

st.set_page_config(page_title="PyPSA Power Dashboard", layout="wide")


@st.cache_resource(show_spinner=False)
def _load_network_from_file(path: str) -> pypsa.Network:
    return pypsa.Network(path)


@st.cache_resource(show_spinner=False)
def _load_demo_network(_name: str, _loader: Callable[[], pypsa.Network]) -> pypsa.Network:
    return _loader()


def _candidate_demo_loaders(region_choice: str) -> list[Tuple[str, Callable[[], pypsa.Network]]]:
    examples = getattr(pypsa, "examples", None)
    if examples is None:
        return []

    if region_choice == "Europe (recommended)":
        candidates = [
            ("SciGRID Germany", "scigrid_de", [{}, {"from_master": True}]),
            ("AC-DC Meshed", "ac_dc_meshed", [{}, {"from_master": True}]),
        ]
    else:
        candidates = [
            ("AC-DC Meshed", "ac_dc_meshed", [{}, {"from_master": True}]),
            ("SciGRID Germany", "scigrid_de", [{}, {"from_master": True}]),
        ]

    out: list[Tuple[str, Callable[[], pypsa.Network]]] = []
    for label, func_name, kwarg_sets in candidates:
        func = getattr(examples, func_name, None)
        if func is None:
            continue

        for kwargs in kwarg_sets:
            def _loader(f=func, kw=kwargs):
                return f(**kw)
            out.append((label, _loader))

    return out


def _calc_generation_by_carrier(n: pypsa.Network) -> pd.DataFrame:
    if n.generators.empty:
        return pd.DataFrame(columns=["carrier", "mwh"])

    p = n.generators_t.p if hasattr(n, "generators_t") and hasattr(n.generators_t, "p") else pd.DataFrame()
    if p.empty:
        return pd.DataFrame(columns=["carrier", "mwh"])

    common = [c for c in p.columns if c in n.generators.index]
    if not common:
        return pd.DataFrame(columns=["carrier", "mwh"])

    gen_mwh = p[common].sum(axis=0)
    carriers = n.generators.loc[common, "carrier"].fillna("unknown")
    out = pd.DataFrame({"carrier": carriers.values, "mwh": gen_mwh.values})
    out = out.groupby("carrier", as_index=False)["mwh"].sum().sort_values("mwh", ascending=False)
    return out


def _calc_dispatch_timeseries(n: pypsa.Network) -> pd.DataFrame:
    if n.generators.empty:
        return pd.DataFrame()

    p = n.generators_t.p if hasattr(n, "generators_t") and hasattr(n.generators_t, "p") else pd.DataFrame()
    if p.empty:
        return pd.DataFrame()

    common = [c for c in p.columns if c in n.generators.index]
    if not common:
        return pd.DataFrame()

    carriers = n.generators.loc[common, "carrier"].fillna("unknown")
    ts = p[common].groupby(carriers, axis=1).sum()
    return ts


def _bus_view(n: pypsa.Network) -> pd.DataFrame:
    if n.buses.empty:
        return pd.DataFrame(columns=["bus", "x", "y", "v_nom", "carrier"])

    b = n.buses.copy()
    b["bus"] = b.index
    for c in ["x", "y", "v_nom", "carrier"]:
        if c not in b.columns:
            b[c] = np.nan
    return b[["bus", "x", "y", "v_nom", "carrier"]]


st.title("PyPSA Interactive Power System Dashboard")
st.caption("Starter webapp for exploring PyPSA networks with interactive charts and filters.")

with st.sidebar:
    st.header("Network Source")
    region = st.selectbox("Default demo region", ["Europe (recommended)", "Generic"])
    source = st.radio("Load mode", ["Built-in PyPSA demo", "Upload .nc network file"])

network: Optional[pypsa.Network] = None
network_label = ""

if source == "Built-in PyPSA demo":
    loaders = _candidate_demo_loaders(region)
    errors = []
    for demo_name, demo_loader in loaders:
        try:
            with st.spinner(f"Loading demo network: {demo_name}..."):
                network = _load_demo_network(f"{demo_name}-{region}", demo_loader)
            network_label = demo_name
            break
        except Exception as exc:
            errors.append(f"{demo_name}: {exc}")

    if network is None:
        if not loaders:
            st.error("No suitable demo loader found in `pypsa.examples`.")
        else:
            st.error("Built-in demo networks failed to load in this environment.")
            st.caption("First errors: " + " | ".join(errors[:3]))
        st.info("Upload a `.nc` PyPSA network file from the sidebar to continue.")
else:
    uploaded = st.sidebar.file_uploader("Upload PyPSA .nc file", type=["nc"])
    if uploaded is not None:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".nc") as tmp:
            tmp.write(uploaded.read())
            tmp_path = tmp.name
        with st.spinner("Loading uploaded network..."):
            network = _load_network_from_file(tmp_path)
        network_label = uploaded.name

if network is None:
    st.warning("No network loaded yet.")
    st.stop()

n = network
st.success(f"Loaded network: {network_label}")

snapshots_count = len(n.snapshots) if hasattr(n, "snapshots") else 0
summary_cols = st.columns(5)
summary_cols[0].metric("Buses", len(n.buses))
summary_cols[1].metric("Lines", len(n.lines))
summary_cols[2].metric("Generators", len(n.generators))
summary_cols[3].metric("Loads", len(n.loads))
summary_cols[4].metric("Snapshots", snapshots_count)

st.divider()

left, right = st.columns([1, 2])
with left:
    st.subheader("Filters")
    if not n.generators.empty and "carrier" in n.generators.columns:
        all_carriers = sorted(c for c in n.generators["carrier"].dropna().unique().tolist())
    else:
        all_carriers = []

    selected_carriers = st.multiselect(
        "Generator carriers",
        options=all_carriers,
        default=all_carriers[: min(8, len(all_carriers))] if all_carriers else [],
    )

    if snapshots_count > 0:
        snap_idx = st.slider("Snapshot index", 0, snapshots_count - 1, min(24, snapshots_count - 1))
    else:
        snap_idx = 0

with right:
    st.subheader("Grid Overview")
    buses = _bus_view(n)
    if buses.empty:
        st.info("No buses to display.")
    elif buses["x"].notna().any() and buses["y"].notna().any():
        fig_map = px.scatter(
            buses,
            x="x",
            y="y",
            color="carrier",
            hover_data=["bus", "v_nom"],
            title="Bus Layout",
            height=420,
        )
        fig_map.update_traces(marker={"size": 7, "opacity": 0.8})
        fig_map.update_layout(xaxis_title="x", yaxis_title="y")
        st.plotly_chart(fig_map, use_container_width=True)
    else:
        st.dataframe(buses.head(100), use_container_width=True)

st.divider()

col1, col2 = st.columns(2)

with col1:
    st.subheader("Generation Mix")
    gen_mix = _calc_generation_by_carrier(n)
    if gen_mix.empty:
        st.info("No generator dispatch data available.")
    else:
        if selected_carriers:
            gen_mix = gen_mix[gen_mix["carrier"].isin(selected_carriers)]
        fig_pie = px.pie(gen_mix, names="carrier", values="mwh", title="Total Generation by Carrier (MWh)")
        st.plotly_chart(fig_pie, use_container_width=True)

with col2:
    st.subheader("Dispatch Time Series")
    dispatch_ts = _calc_dispatch_timeseries(n)
    if dispatch_ts.empty:
        st.info("No dispatch time series available.")
    else:
        if selected_carriers:
            cols = [c for c in dispatch_ts.columns if c in selected_carriers]
            dispatch_ts = dispatch_ts[cols] if cols else pd.DataFrame(index=dispatch_ts.index)

        if dispatch_ts.empty:
            st.info("No data after applying carrier filter.")
        else:
            fig_ts = go.Figure()
            for c in dispatch_ts.columns:
                fig_ts.add_trace(go.Scatter(x=dispatch_ts.index, y=dispatch_ts[c], mode="lines", name=str(c)))
            fig_ts.update_layout(height=420, title="Generator Dispatch by Carrier", yaxis_title="MW")
            st.plotly_chart(fig_ts, use_container_width=True)

st.divider()

st.subheader("Single Snapshot Diagnostics")
if snapshots_count == 0:
    st.info("No snapshots in network.")
else:
    snap = n.snapshots[snap_idx]

    load_total = 0.0
    if hasattr(n, "loads_t") and hasattr(n.loads_t, "p_set") and not n.loads_t.p_set.empty:
        if snap in n.loads_t.p_set.index:
            load_total = float(n.loads_t.p_set.loc[snap].sum())

    gen_total = 0.0
    if hasattr(n, "generators_t") and hasattr(n.generators_t, "p") and not n.generators_t.p.empty:
        if snap in n.generators_t.p.index:
            gen_total = float(n.generators_t.p.loc[snap].sum())

    c1, c2, c3 = st.columns(3)
    c1.metric("Snapshot", str(snap))
    c2.metric("Total Generation (MW)", f"{gen_total:,.1f}")
    c3.metric("Total Load (MW)", f"{load_total:,.1f}")

st.divider()

with st.expander("Raw Network Tables"):
    tables = {
        "buses": n.buses,
        "lines": n.lines,
        "generators": n.generators,
        "loads": n.loads,
    }
    selected_table = st.selectbox("Table", list(tables.keys()))
    st.dataframe(tables[selected_table], use_container_width=True)
