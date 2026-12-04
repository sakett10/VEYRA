"""VEYRA P34.2 Industrial Visual System, Responsive CSS Grid KPIs & Accessibility."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

PALETTE = {
    "bg": "#F4F6F9",
    "surface": "#FFFFFF",
    "muted_surface": "#F0F2F5",
    "border": "#E2E7EF",
    "text": "#172033",
    "muted": "#657084",
    "primary": "#2859C5",
    "secondary_blue": "#EAF0FE",
    "success": "#147A52",
    "success_bg": "#E8F5EF",
    "warning": "#A66A00",
    "warning_bg": "#FEF5E6",
    "critical": "#B42318",
    "critical_bg": "#FEECEB",
    # Aliases for backward compatibility in charts
    "card": "#FFFFFF",
    "secondary": "#E2E7EF",
    "accent": "#2859C5",
    "healthy": "#147A52",
}


def inject_theme_css() -> None:
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

        html, body, .stApp {{
            background-color: {PALETTE["bg"]};
            color: {PALETTE["text"]};
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            overflow-x: clip;
        }}
        .stApp p, .stApp label, .stApp li, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
            color: {PALETTE["text"]};
        }}
        code, pre, .veyra-mono {{
            font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace !important;
            background-color: {PALETTE["muted_surface"]} !important;
            color: {PALETTE["text"]} !important;
            padding: 1px 5px;
            border-radius: 4px;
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
            font-size: clamp(1.1rem, 0.95rem + 0.8vw, 1.45rem) !important;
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
            min-block-size: 44px;
            block-size: auto !important;
            padding-block: 0.45rem !important;
            padding-inline: 0.85rem !important;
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
            background-color: {PALETTE["surface"]} !important;
            color: {PALETTE["text"]} !important;
            border: 1px solid {PALETTE["border"]} !important;
        }}
        div.stButton > button[kind="primary"] {{
            background-color: {PALETTE["primary"]};
            color: #FFFFFF;
            border: none;
        }}
        div.stButton > button[kind="primary"] p, div.stButton > button[kind="primary"] span {{
            color: #FFFFFF !important;
        }}
        [data-testid="stSidebar"] {{
            background-color: {PALETTE["surface"]};
            border-inline-end: 1px solid {PALETTE["border"]};
        }}
        .block-container {{
            padding-block-start: 3.6rem;
            padding-block-end: 2.5rem;
            padding-inline: 1.5rem;
            max-inline-size: 1380px;
        }}
        .veyra-surface {{
            background-color: {PALETTE["surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 8px;
            padding: 16px 20px;
            margin-block-end: 14px;
            overflow-wrap: break-word;
        }}
        .veyra-muted-box {{
            background-color: {PALETTE["muted_surface"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 8px;
            padding: 12px 16px;
            margin-block-end: 12px;
            overflow-wrap: break-word;
        }}
        .veyra-muted {{
            color: {PALETTE["muted"]};
            font-size: 0.90rem;
            line-height: 1.45;
        }}
        .veyra-kicker {{
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            color: {PALETTE["primary"]};
            margin-block-end: 4px;
        }}
        .veyra-pill {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            border: 1px solid transparent;
            white-space: normal;
        }}
        .veyra-pill-pass {{
            background-color: {PALETTE["success_bg"]};
            color: {PALETTE["success"]};
            border-color: #B7DFCE;
        }}
        .veyra-pill-warn {{
            background-color: {PALETTE["warning_bg"]};
            color: {PALETTE["warning"]};
            border-color: #F5D69B;
        }}
        .veyra-pill-fail {{
            background-color: {PALETTE["critical_bg"]};
            color: {PALETTE["critical"]};
            border-color: #F6BDB8;
        }}
        .veyra-pill-info {{
            background-color: {PALETTE["secondary_blue"]};
            color: {PALETTE["primary"]};
            border-color: #C3D4FA;
        }}
        .veyra-pill-muted {{
            background-color: {PALETTE["muted_surface"]};
            color: {PALETTE["muted"]};
            border-color: {PALETTE["border"]};
        }}
        .veyra-stepper {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(min(100%, 155px), 1fr));
            gap: 8px;
            margin-block: 12px 18px;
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
            color: {PALETTE["primary"]};
        }}
        .veyra-step-done {{
            background-color: {PALETTE["success_bg"]};
            border-color: #B7DFCE;
            color: {PALETTE["success"]};
        }}
        .veyra-kpi-wrap {{
            container-type: inline-size;
            inline-size: 100%;
            margin-block: 6px 16px;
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
            border-radius: 8px;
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
            font-size: clamp(1.12rem, 0.96rem + 0.9cqi, 1.42rem);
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
            border-radius: 8px;
            padding: 12px 14px;
        }}
        button:focus-visible, input:focus-visible, select:focus-visible, [tabindex]:focus-visible {{
            outline: 2px solid {PALETTE["primary"]} !important;
            outline-offset: 2px !important;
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
    """Render a genuinely responsive CSS Grid of KPI cards that never truncates labels or values."""
    cards_html: list[str] = []
    for item in items:
        label = html.escape(str(item.get("label", "")))
        value = html.escape(str(item.get("value", "")))
        sub = item.get("sub")
        tone = str(item.get("tone", "")).strip().lower()
        tone_cls = (
            f" veyra-kpi-card-{tone}" if tone in ("pass", "warn", "fail", "info") else ""
        )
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


def status_pill(label: str, tone: str = "info") -> str:
    cls = {
        "pass": "veyra-pill-pass",
        "warn": "veyra-pill-warn",
        "fail": "veyra-pill-fail",
        "info": "veyra-pill-info",
        "muted": "veyra-pill-muted",
    }.get(tone, "veyra-pill-info")
    return f'<span class="veyra-pill {cls}">{label}</span>'
