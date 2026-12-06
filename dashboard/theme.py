"""VEYRA Industrial Design System (Dark Graphite-Navy + Restrained Indigo + Semantic Badges)."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

PALETTE = {
    "bg": "#0B101B",
    "surface": "#121926",
    "muted_surface": "#182235",
    "elevated": "#1E2B42",
    "border": "#243047",
    "text": "#EEF2F8",
    "muted": "#9AA8C0",
    "primary": "#6366F1",
    "blue": "#4F8BFF",
    "secondary_blue": "#1B2244",
    "success": "#22C55E",
    "success_bg": "#0F2D21",
    "warning": "#F59E0B",
    "warning_bg": "#33230B",
    "critical": "#EF4444",
    "critical_bg": "#37151B",
    "muted_bg": "#1C2536",
    "muted_fg": "#94A3B8",
    # Aliases for backward compatibility in charts
    "card": "#121926",
    "secondary": "#243047",
    "accent": "#6366F1",
    "healthy": "#22C55E",
}

_STATUS_ICONS: dict[str, str] = {
    "pass": "✓",
    "warn": "!",
    "fail": "✕",
    "info": "◆",
    "muted": "○",
}


def inject_theme_css() -> None:
    st.markdown(
        f"""
        <style>
        html, body, .stApp {{
            background-color: {PALETTE["bg"]};
            color: {PALETTE["text"]};
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            overflow-x: clip;
        }}
        .stApp p, .stApp label, .stApp li, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
            color: {PALETTE["text"]};
        }}
        code, pre, .veyra-mono {{
            font-family: 'Cascadia Code', 'JetBrains Mono', ui-monospace, Consolas, monospace !important;
            background-color: {PALETTE["muted_surface"]} !important;
            color: #DCE5F8 !important;
            padding: 1px 6px;
            border-radius: 4px;
            border: 1px solid {PALETTE["border"]};
            overflow-wrap: anywhere;
        }}
        [data-testid="stHorizontalBlock"], [data-testid="column"] {{
            min-inline-size: 0;
        }}
        [data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{
            color: {PALETTE["text"]} !important;
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: clip !important;
            overflow-wrap: break-word !important;
        }}
        [data-testid="stMetricValue"] {{
            font-size: clamp(1.1rem, 0.95rem + 0.8vw, 1.42rem) !important;
            line-height: 1.25 !important;
        }}
        [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {{
            color: {PALETTE["muted"]} !important;
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: clip !important;
            overflow-wrap: break-word !important;
        }}
        div.stButton > button, div.stDownloadButton > button {{
            min-block-size: 42px;
            block-size: auto !important;
            padding-block: 0.42rem !important;
            padding-inline: 0.9rem !important;
            border-radius: 6px;
            font-weight: 600;
            white-space: normal !important;
            word-break: normal !important;
            overflow-wrap: normal !important;
            line-height: 1.3 !important;
        }}
        div.stButton > button p, div.stDownloadButton > button p {{
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: clip !important;
            margin: 0 !important;
        }}
        div.stButton > button:not([kind="primary"]), div.stDownloadButton > button {{
            background-color: {PALETTE["muted_surface"]} !important;
            color: {PALETTE["text"]} !important;
            border: 1px solid {PALETTE["border"]} !important;
        }}
        div.stButton > button:not([kind="primary"]):hover, div.stDownloadButton > button:hover {{
            background-color: {PALETTE["elevated"]} !important;
            border-color: {PALETTE["primary"]} !important;
        }}
        div.stButton > button[kind="primary"] {{
            background-color: {PALETTE["primary"]} !important;
            color: #FFFFFF !important;
            border: 1px solid #818CF8 !important;
        }}
        div.stButton > button[kind="primary"] p, div.stButton > button[kind="primary"] span {{
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }}
        [data-testid="stSidebar"] {{
            background-color: {PALETTE["surface"]} !important;
            border-inline-end: 1px solid {PALETTE["border"]};
            overflow-x: hidden !important;
        }}
        [data-testid="stSidebar"] > div,
        [data-testid="stSidebarUserContent"] {{
            overflow-x: hidden !important;
            max-width: 100% !important;
        }}
        [data-testid="stSidebar"] * {{
            color: {PALETTE["text"]};
            overflow-wrap: anywhere;
            word-break: break-word;
        }}
        [data-testid="stFileUploader"] section {{
            background-color: {PALETTE["muted_surface"]} !important;
            border: 1px dashed {PALETTE["border"]} !important;
            border-radius: 6px;
        }}
        [data-testid="stExpander"] {{
            background-color: {PALETTE["surface"]} !important;
            border: 1px solid {PALETTE["border"]} !important;
            border-radius: 6px;
        }}
        .block-container {{
            padding-block-start: 3.4rem;
            padding-block-end: 2.5rem;
            padding-inline: 1.5rem;
            max-inline-size: 1420px;
        }}
        .veyra-surface {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 15px 18px;
            margin-block-end: 14px;
            overflow-wrap: break-word;
        }}
        .veyra-muted-box {{
            background-color: {PALETTE["muted_surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 12px 16px;
            margin-block-end: 12px;
            overflow-wrap: break-word;
        }}
        .veyra-muted {{
            color: {PALETTE["muted"]} !important;
            font-size: 0.90rem;
            line-height: 1.48;
        }}
        .veyra-kicker {{
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #93A5FF !important;
            margin-block-end: 4px;
        }}
        .veyra-pill {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 4px;
            font-size: 0.77rem;
            font-weight: 600;
            border: 1px solid transparent;
            white-space: normal;
        }}
        .veyra-pill-pass {{
            background-color: {PALETTE["success_bg"]};
            color: {PALETTE["success"]} !important;
            border-color: #1D5E41;
        }}
        .veyra-pill-warn {{
            background-color: {PALETTE["warning_bg"]};
            color: {PALETTE["warning"]} !important;
            border-color: #6E4A12;
        }}
        .veyra-pill-fail {{
            background-color: {PALETTE["critical_bg"]};
            color: {PALETTE["critical"]} !important;
            border-color: #77252B;
        }}
        .veyra-pill-info {{
            background-color: {PALETTE["secondary_blue"]};
            color: #A5B4FC !important;
            border-color: #3D488F;
        }}
        .veyra-pill-muted {{
            background-color: {PALETTE["muted_bg"]};
            color: {PALETTE["muted_fg"]} !important;
            border-color: {PALETTE["border"]};
        }}
        .veyra-answer-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(min(100%, 236px), 1fr));
            gap: 10px;
            margin-block: 2px 14px;
        }}
        .veyra-answer-card {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 12px 14px;
            min-inline-size: 0;
        }}
        .veyra-answer-q {{
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.07em;
            text-transform: uppercase;
            color: {PALETTE["muted"]} !important;
            margin-block-end: 6px;
        }}
        .veyra-answer-a {{
            font-size: 0.87rem;
            line-height: 1.5;
            color: {PALETTE["text"]};
            white-space: normal;
            overflow-wrap: break-word;
        }}
        .veyra-flow {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(min(100%, 205px), 1fr));
            gap: 10px;
            margin-block: 4px 12px;
        }}
        .veyra-flow-step {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 10px 12px;
            min-inline-size: 0;
        }}
        .veyra-flow-step-info {{ border-inline-start: 3px solid {PALETTE["primary"]}; }}
        .veyra-flow-step-warn {{ border-inline-start: 3px solid {PALETTE["warning"]}; }}
        .veyra-flow-step-fail {{ border-inline-start: 3px solid {PALETTE["critical"]}; }}
        .veyra-flow-step-pass {{ border-inline-start: 3px solid {PALETTE["success"]}; }}
        .veyra-flow-title {{
            font-size: 0.86rem;
            font-weight: 700;
            margin-block-end: 4px;
        }}
        .veyra-flow-body {{
            font-size: 0.80rem;
            line-height: 1.45;
            color: {PALETTE["muted"]};
            white-space: normal;
            overflow-wrap: break-word;
        }}
        .veyra-stepper {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(min(100%, 155px), 1fr));
            gap: 8px;
            margin-block: 10px 16px;
            inline-size: 100%;
        }}
        .veyra-step {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 8px 10px;
            font-size: 0.80rem;
            font-weight: 600;
            color: {PALETTE["muted"]};
            min-inline-size: 0;
            overflow-wrap: break-word;
        }}
        .veyra-step-active {{
            background-color: {PALETTE["secondary_blue"]};
            border-color: {PALETTE["primary"]};
            color: #C7D2FE !important;
        }}
        .veyra-step-done {{
            background-color: {PALETTE["success_bg"]};
            border-color: #1D5E41;
            color: {PALETTE["success"]} !important;
        }}
        .veyra-kpi-wrap {{
            container-type: inline-size;
            inline-size: 100%;
            margin-block: 6px 14px;
        }}
        .veyra-kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(min(100%, var(--kpi-min, 185px)), 1fr));
            gap: 10px;
            inline-size: 100%;
        }}
        .veyra-kpi-card {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 12px 14px;
            min-inline-size: 0;
            display: flex;
            flex-direction: column;
            gap: 4px;
        }}
        .veyra-kpi-card-pass {{ border-inline-start: 3px solid {PALETTE["success"]}; }}
        .veyra-kpi-card-warn {{ border-inline-start: 3px solid {PALETTE["warning"]}; }}
        .veyra-kpi-card-fail {{ border-inline-start: 3px solid {PALETTE["critical"]}; }}
        .veyra-kpi-card-info {{ border-inline-start: 3px solid {PALETTE["primary"]}; }}
        .veyra-kpi-label {{
            font-size: 0.80rem;
            font-weight: 600;
            color: {PALETTE["muted"]} !important;
            line-height: 1.3;
            white-space: normal;
            overflow-wrap: break-word;
        }}
        .veyra-kpi-value {{
            font-size: clamp(1.10rem, 0.95rem + 0.85cqi, 1.38rem);
            font-weight: 700;
            color: {PALETTE["text"]} !important;
            line-height: 1.25;
            white-space: normal;
            overflow-wrap: break-word;
        }}
        .veyra-kpi-sub {{
            font-size: 0.76rem;
            color: {PALETTE["muted"]} !important;
            line-height: 1.3;
            white-space: normal;
            overflow-wrap: break-word;
        }}
        div[data-testid="stMetric"] {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 6px;
            padding: 12px 14px;
        }}
        button:focus-visible, input:focus-visible, select:focus-visible, [tabindex]:focus-visible {{
            outline: 2px solid {PALETTE["primary"]} !important;
            outline-offset: 2px !important;
        }}
        .veyra-audit-row {{
            display: grid;
            grid-template-columns: 220px minmax(0, 1fr);
            gap: 12px;
            padding: 8px 0;
            border-bottom: 1px solid rgba(148, 163, 184, 0.14);
            align-items: start;
        }}
        .veyra-gt-row {{
            display: grid;
            grid-template-columns: minmax(0, 1.2fr) minmax(0, 1.1fr) auto minmax(0, 1.8fr);
            gap: 10px 14px;
            padding: 10px 0;
            border-bottom: 1px solid rgba(148, 163, 184, 0.14);
            align-items: start;
        }}
        @media (max-width: 900px) {{
            .veyra-audit-row,
            .veyra-gt-row {{
                grid-template-columns: 1fr;
                gap: 6px;
            }}
        }}
        @media (max-width: 768px) {{
            .block-container {{
                padding-inline: 0.9rem;
                padding-block-start: 3.4rem;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_grid(
    items: list[dict[str, Any]],
    *,
    min_card_px: int = 185,
) -> None:
    """Render a responsive CSS Grid of KPI cards without label or value truncation."""
    cards_html: list[str] = []
    for item in items:
        label = html.escape(str(item.get("label", "")))
        value = html.escape(str(item.get("value", "")))
        sub = item.get("sub")
        tone = str(item.get("tone", "")).strip().lower()
        tone_cls = f" veyra-kpi-card-{tone}" if tone in ("pass", "warn", "fail", "info") else ""
        sub_html = f'<div class="veyra-kpi-sub">{html.escape(str(sub))}</div>' if sub else ""
        cards_html.append(
            f'<div class="veyra-kpi-card{tone_cls}" data-veyra-kpi="true">'
            f'<div class="veyra-kpi-label">{label}</div>'
            f'<div class="veyra-kpi-value">{value}</div>'
            f"{sub_html}"
            f"</div>"
        )
    st.markdown(
        f'<div class="veyra-kpi-wrap">'
        f'<div class="veyra-kpi-grid" style="--kpi-min: {int(min_card_px)}px;">'
        f'{"".join(cards_html)}'
        f"</div></div>",
        unsafe_allow_html=True,
    )


def status_pill(label: str, tone: str = "info", *, with_icon: bool = True) -> str:
    """Render a semantic pill pairing color + symbol prefix + text label (never color alone)."""
    norm_tone = tone if tone in ("pass", "warn", "fail", "info", "muted") else "info"
    icon = _STATUS_ICONS[norm_tone]
    text = f"{icon} {label}" if with_icon and not str(label).startswith(icon) else str(label)
    return f'<span class="veyra-pill veyra-pill-{norm_tone}">{html.escape(text)}</span>'


def execution_state_badge(state: str) -> str:
    """Render explicit Phase 4 execution state pill (Ready | Running | Completed | Rejected | Failed)."""
    mapping = {
        "Ready": ("STATE: READY", "muted"),
        "Running": ("STATE: RUNNING", "info"),
        "Completed": ("STATE: COMPLETED", "pass"),
        "Rejected": ("STATE: REJECTED", "warn"),
        "Failed": ("STATE: FAILED", "fail"),
    }
    label, tone = mapping.get(state, (f"STATE: {state.upper()}", "muted"))
    return status_pill(label, tone)


def provenance_badge(kind: str) -> str:
    """Render explicit evidence provenance pill (OBSERVED | INFERRED | RECONSTRUCTED | UNAVAILABLE | REJECTED)."""
    mapping = {
        "OBSERVED": ("OBSERVED", "pass"),
        "INFERRED": ("INFERRED", "info"),
        "RECONSTRUCTED": ("RECONSTRUCTED", "info"),
        "UNAVAILABLE": ("UNAVAILABLE", "muted"),
        "REJECTED": ("REJECTED", "fail"),
    }
    label, tone = mapping.get(kind.upper(), (kind.upper(), "muted"))
    return status_pill(label, tone)
