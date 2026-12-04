"""Reusable Plotly visualization builders for the VEYRA P34 Industrial Dashboard."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dashboard.theme import PALETTE
from veyra.product.real_data import CHANNEL_UNITS


def _style_fig(
    fig: go.Figure, title: str, x_title: str, y_title: str, height: int = 380
) -> go.Figure:
    fig.update_layout(
        title={
            "text": title,
            "x": 0.01,
            "xanchor": "left",
            "y": 0.96,
            "yanchor": "top",
            "font": {"size": 14, "color": PALETTE["text"]},
        },
        xaxis_title=x_title,
        yaxis_title=y_title,
        height=height,
        paper_bgcolor=PALETTE["surface"],
        plot_bgcolor=PALETTE["surface"],
        font={
            "color": PALETTE["text"],
            "family": "Inter, -apple-system, Segoe UI, sans-serif",
            "size": 12,
        },
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.28,
            "xanchor": "left",
            "x": 0,
        },
        margin={"l": 52, "r": 20, "t": 54, "b": 96},
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=True, gridcolor=PALETTE["border"], zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor=PALETTE["border"], zeroline=False)
    return fig


def plot_representative_waveform(values: list[float | None], sensor: str, raw_len: int) -> go.Figure:
    unit = CHANNEL_UNITS.get(sensor, "units")
    x = np.linspace(0.0, 60.0, num=len(values)) if values else np.array([])
    fig = go.Figure()
    if len(values) > 0:
        fig.add_trace(
            go.Scatter(
                x=x,
                y=values,
                mode="lines",
                name=f"{sensor} cycle 0 ({raw_len} raw samples)",
                line={"color": PALETTE["primary"], "width": 2},
                connectgaps=False,
            )
        )
    return _style_fig(
        fig,
        f"Representative Cycle Waveform: {sensor} (downsampled to {len(values)} pts from {raw_len})",
        "Cycle Time (s)",
        f"{sensor} ({unit})",
        height=300,
    )


def plot_cycle_trend(feature_df: pd.DataFrame, sensor: str) -> go.Figure:
    unit = CHANNEL_UNITS.get(sensor, "units")
    fig = go.Figure()
    col_mean = f"{sensor}_mean"
    col_min = f"{sensor}_min"
    col_max = f"{sensor}_max"
    if col_mean in feature_df.columns:
        x = np.arange(len(feature_df))
        if col_min in feature_df.columns and col_max in feature_df.columns:
            fig.add_trace(
                go.Scatter(
                    x=np.concatenate([x, x[::-1]]),
                    y=np.concatenate([feature_df[col_max].to_numpy(), feature_df[col_min].to_numpy()[::-1]]),
                    fill="toself",
                    fillcolor="rgba(40, 89, 197, 0.12)",
                    line={"color": "rgba(255,255,255,0)"},
                    name="Cycle min–max envelope",
                    hoverinfo="skip",
                )
            )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=feature_df[col_mean],
                mode="lines",
                name=f"{sensor} cycle mean",
                line={"color": PALETTE["primary"], "width": 1.8},
            )
        )
    return _style_fig(
        fig,
        f"Cycle-by-Cycle Summary Trend: {sensor} ({len(feature_df)} cycles)",
        "Cycle Index",
        f"{sensor} ({unit})",
        height=300,
    )


def plot_reliability_comparison(exp_df: pd.DataFrame) -> go.Figure:
    sub = exp_df[exp_df["reliability_estimate"].notna()].copy()
    color_map = {
        "PRESENT_AND_HEALTHY": PALETTE["success"],
        "PRESENT_AND_SUSPECT": PALETTE["warning"],
        "PRESENT_AND_DEGRADED": PALETTE["warning"],
        "PRESENT_AND_QUARANTINED": PALETTE["critical"],
        "INSUFFICIENT_EVIDENCE": PALETTE["muted"],
    }
    if sub.empty:
        fig = go.Figure()
        return _style_fig(fig, "Per-Sensor Reliability (Unavailable)", "Physical Sensor", "Reliability [0, 1]", height=300)
    color_col = "evidence_state" if "evidence_state" in sub.columns else "detected_status"
    fig = px.bar(
        sub,
        x="sensor_identity",
        y="reliability_estimate",
        color=color_col,
        color_discrete_map=color_map,
        hover_data=["physical_modality", "fault_hypothesis", "decision_state"],
    )
    fig.update_yaxes(range=[0.0, 1.05])
    return _style_fig(
        fig,
        "Per-Sensor Heuristic Reliability Score (Uploaded Valid Channels Only)",
        "Physical Sensor",
        "Heuristic Reliability Score [0, 1]",
        height=340,
    )


def plot_uncertainty_intervals_by_sensor(
    exp_df: pd.DataFrame,
    scales: dict[str, float] | None = None,
) -> go.Figure:
    """Plot observed vs inferred values normalized by training channel scale (never plotting y=0 for missing/rejected)."""
    fig = go.Figure()
    obs = exp_df[(exp_df["detected_status"] == "OBSERVED") & exp_df["original_observed_value"].notna()].copy()
    inf = exp_df[exp_df["reconstruction_available"] & exp_df["reconstructed_value"].notna()].copy()

    def _norm(s: str, val: float) -> float:
        if scales and s in scales and scales[s] > 0:
            return float(val) / float(scales[s])
        return float(val)

    y_label = "Value / Train Scale (dimensionless)" if scales else "Cycle Mean (native units)"

    if not obs.empty:
        y_obs = [_norm(r["sensor_identity"], r["original_observed_value"]) for _, r in obs.iterrows()]
        fig.add_trace(
            go.Scatter(
                x=obs["sensor_identity"],
                y=y_obs,
                mode="markers",
                marker={"color": PALETTE["success"], "size": 10},
                name="Observed (healthy)",
                customdata=np.stack([obs["original_observed_value"], obs["unit"]], axis=1),
                hovertemplate="%{x}: %{customdata[0]:.3f} %{customdata[1]}<extra>Observed</extra>",
            )
        )
    if not inf.empty:
        y_inf = [_norm(r["sensor_identity"], r["reconstructed_value"]) for _, r in inf.iterrows()]
        hw = [
            _norm(r["sensor_identity"], (r["uncertainty_width"] or 0.0) / 2.0)
            for _, r in inf.iterrows()
        ]
        fig.add_trace(
            go.Scatter(
                x=inf["sensor_identity"],
                y=y_inf,
                error_y={"type": "data", "array": hw, "visible": True, "color": PALETTE["primary"]},
                mode="markers",
                marker={"color": PALETTE["primary"], "symbol": "diamond", "size": 10},
                name="Inferred (±conformal half-width)",
                customdata=np.stack([inf["reconstructed_value"], inf["unit"]], axis=1),
                hovertemplate="%{x}: %{customdata[0]:.3f} %{customdata[1]}<extra>Reconstructed</extra>",
            )
        )
    return _style_fig(
        fig,
        "Observed vs. Reconstructed Estimates (Missing/Rejected Channels Withheld)",
        "Physical Sensor",
        y_label,
        height=350,
    )


def plot_single_sensor_multicycle(
    feature_df: pd.DataFrame,
    res: object,
    sensor: str,
    *,
    is_uploaded: bool,
) -> go.Figure:
    """Interactive signal comparison across cycles for one sensor (never fabricates observed for missing)."""
    unit = CHANNEL_UNITS.get(sensor, "units")
    x = np.arange(len(feature_df))
    fig = go.Figure()

    if is_uploaded and f"{sensor}_mean" in feature_df.columns:
        obs = feature_df[f"{sensor}_mean"].to_numpy(dtype=np.float64)
        fig.add_trace(
            go.Scatter(
                x=x,
                y=obs,
                mode="lines+markers" if len(x) <= 50 else "lines",
                name=f"Observed {sensor} ({unit})",
                line={"color": PALETTE["text"], "width": 2},
                connectgaps=False,
            )
        )

    masks = res.detector_masks[sensor].to_numpy(dtype=bool)
    if masks.any():
        rec_vals = res.gated_reconstructed_means[sensor].to_numpy(dtype=np.float64)
        iv = res.uncertainty_intervals.get(sensor)
        if iv is not None:
            lo_full = np.full(len(x), np.nan)
            hi_full = np.full(len(x), np.nan)
            lo_full[masks] = iv["lower"]
            hi_full[masks] = iv["upper"]
            fig.add_trace(
                go.Scatter(
                    x=x[masks],
                    y=hi_full[masks],
                    mode="markers",
                    marker={"size": 4, "color": "rgba(40, 89, 197, 0.35)"},
                    name="90% Conformal Upper",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=x[masks],
                    y=lo_full[masks],
                    mode="markers",
                    marker={"size": 4, "color": "rgba(40, 89, 197, 0.35)"},
                    name="90% Conformal Lower",
                )
            )
        fig.add_trace(
            go.Scatter(
                x=x[masks],
                y=rec_vals[masks],
                mode="markers",
                marker={"symbol": "diamond", "size": 8, "color": PALETTE["primary"]},
                name="Accepted/Degraded Reconstruction",
            )
        )
    return _style_fig(
        fig,
        f"Multi-Cycle Signal & Reconstruction: {sensor}",
        "Cycle Index",
        f"{sensor} ({unit})",
        height=350,
    )


def plot_original_timeseries(
    series_df: pd.DataFrame, sensor: str, x_col: str = "cycle_step"
) -> go.Figure:
    unit = CHANNEL_UNITS.get(sensor, "units")
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=series_df[x_col],
            y=series_df[f"{sensor}_mean"],
            mode="lines+markers",
            name=f"Original {sensor} ({unit})",
            line={"color": PALETTE["primary"], "width": 2},
            connectgaps=False,
        )
    )
    return _style_fig(fig, f"Original Sensor Signal: {sensor}", "Time / Cycle Step", f"{sensor} ({unit})")


def plot_observed_vs_reconstructed(
    seq_df: pd.DataFrame,
    sensor: str,
    x_col: str = "episode_step",
) -> go.Figure:
    unit = CHANNEL_UNITS.get(sensor, "units")
    fig = go.Figure()
    if "original_mean" in seq_df.columns:
        fig.add_trace(
            go.Scatter(
                x=seq_df[x_col],
                y=seq_df["original_mean"],
                mode="lines",
                name="Withheld Ground Truth",
                line={"color": PALETTE["muted"], "dash": "dot"},
            )
        )
    fig.add_trace(
        go.Scatter(
            x=seq_df[x_col],
            y=seq_df["observed_mean"],
            mode="lines+markers",
            name="Observed (fault/missing gaps)",
            line={"color": PALETTE["text"], "width": 2},
            connectgaps=False,
        )
    )
    if "reconstructed_mean" in seq_df.columns:
        fig.add_trace(
            go.Scatter(
                x=seq_df[x_col],
                y=seq_df["reconstructed_mean"],
                mode="lines+markers",
                marker={"symbol": "diamond", "size": 7},
                name="Inferred Reconstruction",
                line={"color": PALETTE["primary"], "width": 2},
            )
        )
    if "lower" in seq_df.columns and "upper" in seq_df.columns:
        valid = seq_df["lower"].notna() & seq_df["upper"].notna()
        if valid.any():
            sub = seq_df.loc[valid]
            fig.add_trace(
                go.Scatter(
                    x=pd.concat([sub[x_col], sub[x_col].iloc[::-1]]),
                    y=pd.concat([sub["upper"], sub["lower"].iloc[::-1]]),
                    fill="toself",
                    fillcolor="rgba(40, 89, 197, 0.14)",
                    line={"color": "rgba(255,255,255,0)"},
                    name="90% Conformal Interval",
                    hoverinfo="skip",
                )
            )
    return _style_fig(
        fig,
        f"Observed vs. Inferred Signal & Conformal Uncertainty ({sensor})",
        "Step / Cycle",
        f"{sensor} ({unit})",
    )


def plot_reconstruction_error_over_time(
    seq_df: pd.DataFrame, sensor: str, x_col: str = "episode_step"
) -> go.Figure:
    unit = CHANNEL_UNITS.get(sensor, "units")
    fig = go.Figure()
    if "abs_error" in seq_df.columns:
        fig.add_trace(
            go.Bar(
                x=seq_df[x_col],
                y=seq_df["abs_error"],
                name=f"Absolute Error ({unit})",
                marker_color=PALETTE["primary"],
            )
        )
    return _style_fig(fig, f"Reconstruction Error Over Time ({sensor})", "Step / Cycle", f"|Error| ({unit})")


def plot_fault_and_recovery_timeline(trace_df: pd.DataFrame, sensor: str) -> go.Figure:
    fig = go.Figure()
    score_col = (
        "anomaly_score"
        if "anomaly_score" in trace_df.columns
        else ("fault_prob" if "fault_prob" in trace_df.columns else None)
    )
    if score_col is not None:
        fig.add_trace(
            go.Scatter(
                x=trace_df["episode_step"],
                y=trace_df[score_col],
                mode="lines+markers",
                name="Detector Anomaly Score (Uncalibrated)",
                line={"color": PALETTE["critical"], "width": 2},
            )
        )
    if "ewma_res" in trace_df.columns:
        fig.add_trace(
            go.Scatter(
                x=trace_df["episode_step"],
                y=trace_df["ewma_res"],
                mode="lines+markers",
                name="EWMA Normalized Residual",
                line={"color": PALETTE["warning"], "width": 2},
            )
        )
    fig.update_yaxes(
        range=[0.0, max(2.0, float(trace_df.get("ewma_res", pd.Series([1.0])).max()) * 1.1)]
    )
    return _style_fig(
        fig,
        f"Fault Detection & Recovery Lifecycle Timeline ({sensor})",
        "Episode Step",
        "Score / Normalized Residual",
    )


def plot_sensor_coverage_vs_target(per_sensor_df: pd.DataFrame) -> go.Figure:
    sub = per_sensor_df[per_sensor_df["conformal_coverage"].notna()].copy()
    sub["Status"] = np.where(sub["conformal_coverage"] < 0.90, "Undercovered (<0.90)", "Meets >=0.90")
    fig = px.bar(
        sub,
        x="sensor",
        y="conformal_coverage",
        color="Status",
        color_discrete_map={"Meets >=0.90": PALETTE["success"], "Undercovered (<0.90)": PALETTE["critical"]},
        text_auto=".3f",
    )
    fig.add_hline(y=0.90, line_dash="dash", line_color=PALETTE["text"], annotation_text="90% Target")
    fig.update_yaxes(range=[0.0, 1.08])
    return _style_fig(fig, "Per-Sensor Empirical Conformal Coverage vs. 90% Target", "Physical Sensor", "Coverage", height=350)


def plot_fault_family_metrics(fam_df: pd.DataFrame) -> go.Figure:
    sub = fam_df[fam_df["f1"].notna()].copy()
    fig = px.bar(
        sub,
        x="fault_family",
        y=["precision", "recall", "f1"],
        barmode="group",
        color_discrete_sequence=[PALETTE["primary"], PALETTE["success"], PALETTE["warning"]],
    )
    fig.update_yaxes(range=[0.0, 1.08])
    return _style_fig(fig, "Synthetic Fault-Family Detection Performance", "Fault Family", "Score", height=350)


def plot_confusion_matrix(cm: np.ndarray, labels: list[str], title: str) -> go.Figure:
    fig = px.imshow(
        cm,
        x=labels,
        y=labels,
        text_auto=True,
        color_continuous_scale="Blues",
        aspect="auto",
    )
    return _style_fig(fig, title, "Predicted Class", "True Class", height=320)


def plot_benchmark_comparison(
    bench_df: pd.DataFrame, x_col: str, y_col: str, title: str
) -> go.Figure:
    fig = px.bar(bench_df, x=x_col, y=y_col, color=x_col, text_auto=".4f")
    return _style_fig(fig, title, x_col, y_col, height=340)


def plot_cross_modal_relationship(df: pd.DataFrame, x_ch: str, y_ch: str) -> go.Figure:
    ux = CHANNEL_UNITS.get(x_ch, "")
    uy = CHANNEL_UNITS.get(y_ch, "")
    color_col = "cooler" if "cooler" in df.columns else None
    fig = px.scatter(df, x=f"{x_ch}_mean", y=f"{y_ch}_mean", color=color_col, opacity=0.75)
    return _style_fig(fig, f"Cross-Modal Relationship: {x_ch} vs. {y_ch}", f"{x_ch} ({ux})", f"{y_ch} ({uy})")
