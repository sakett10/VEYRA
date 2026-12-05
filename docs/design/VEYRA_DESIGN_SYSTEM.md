# VEYRA Design System (`VEYRA Industrial Intelligence Workstation`)

**Version:** `2.0` (`2026-12-04`)  
**Informed By (Patterns Extracted, Zero Proprietary Copying):**
- *Siemens Insights Hub Monitor* & *Asset Health and Maintenance*: distributed asset hierarchy (`5` physical modalities -> `14` sensors), fleet health severity mapping, unified time/cycle scoping, rule-triggered event stream linking incidents directly to time-series telemetry.
- *Grafana Dashboard & Panel Best Practices*: top-down incident triage hierarchy (*Overview Status* -> *Trends & Thresholds* -> *Forensic Audit Logs*), explicit units & non-zero-exaggerating axes on every chart, single-purpose panels without decorative fluff, discrete state timelines (`HEALTHY` / `QUARANTINED` / `RECOVERING`), and dynamic template-variable drill-down (`sensor`, `cycle`, `fault scenario`).

---

## 1. Visual Identity & Color Semantics

- **Canvas & Surface Hierarchy (Dark Graphite-Navy, Zero Decorative Glow/Gradients):**
  - Canvas background: `#0B101B`
  - Primary panel surface: `#121926` (`1px solid #243047` hairline border)
  - Inset / muted surface: `#182235`
  - Hover / elevated control: `#1E2B42`
  - Primary typography: `#EEF2F8` (AA/AAA high contrast)
  - Secondary / metadata typography: `#9AA8C0`
  - Restrained Indigo / Blue analytical accent: `#6366F1` (indigo) & `#4F8BFF` (precision blue)

- **Strict Semantic Palette (Color + Icon + Text Label — Never Color Alone):**

| Meaning / Taxonomy State | Color Token | Hex | Required Icon Prefix | Used For |
|---|---|---|---|---|
| **Validated / Healthy / Observed** | Green | `#22C55E` (`bg #0F2D21`) | `✓` | `PRESENT_AND_HEALTHY`, `OBSERVED`, `ACCEPT`, `PASS`, `Completed` |
| **Degraded / Suspect / Caution** | Amber | `#F59E0B` (`bg #33230B`) | `!` | `PRESENT_AND_SUSPECT`, `PRESENT_AND_DEGRADED`, `DEGRADED`, `RECOVERING`, warning states |
| **Critical / Quarantined / Rejected / Failed** | Red | `#EF4444` (`bg #37151B`) | `✕` | `PRESENT_AND_QUARANTINED`, `REJECT`, `REJECTED`, `PRESENT_BUT_INVALID`, `Failed` |
| **Analytical / Inferred / Reconstructed** | Indigo-Blue | `#6366F1` / `#4F8BFF` (`bg #1A2044`) | `◆` | `INFERRED`, `RECONSTRUCTED`, conformal intervals, running inference (`Running`) |
| **Unavailable / Unknown / Ready** | Slate Grey | `#94A3B8` (`bg #1C2536`) | `○` | `UNAVAILABLE`, `MISSING_FROM_UPLOAD`, `INSUFFICIENT_EVIDENCE`, `Ready` |

---

## 2. Typography & Information Density

- **Offline System Font Stack (Zero External Font CDN Dependencies):**
  - UI Sans: `'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif`
  - Technical / Monospace (`Analysis ID`, scores, `tau_c`, intervals, states): `'Cascadia Code', ui-monospace, Consolas, monospace`
- **Minimum Readable Sizes:** Section headings `1.55–1.72rem`, subheaders `1.12–1.25rem`, KPI values `clamp(1.10rem, 0.95rem + 0.85cqi, 1.40rem)`, body/table text `0.90–0.95rem`, captions/kickers `>= 0.75rem`. No tiny unreadable text.
- **Dense Technical Utility:** Every overview panel drives action or triage (no decorative telemetry animations, no 3D models, no fake live ticker counters).

---

## 3. Navigation & 5-Workspace Layout Principles

1. **Operations Overview (`Overview`):** Answers *"What is happening right now?"* in `< 10` seconds with overall execution state (`Ready | Running | Completed | Rejected | Failed`), sensor availability/health breakdown, recent recovery & gate decisions, provenance banner, dataset context, and **one-click jump buttons** into Sensor Intelligence, Recovery Studio, and Evidence & Audit.
2. **Sensor Intelligence (`Sensor Intelligence`):** Grouped 14-sensor matrix (`Pressure PS1–PS6`, `Electrical EPS1`, `Flow FS1–FS2`, `Temperature TS1–TS4`, `Vibration VS1`) with modality filter + single-sensor drill-down displaying all 10 required telemetry & provenance attributes in native units.
3. **Recovery Studio (`Recovery Studio`):** Guided `STEP A` through `STEP E` live demonstration workspace supporting both permitted (`ACCEPT`/`DEGRADED`) and **real rejected (`EvidenceGate = REJECT`)** outcomes + multi-cycle quarantine/recovery trace.
4. **Model Validation (`Model Validation`):** Scientific benchmark verification strictly separating synthetic fault injection, native equipment targets, missing field sensor-fault ground truth, and external synthetic-window tests, plus dynamic per-sensor conformal coverage limits.
5. **Evidence & Audit (`Evidence & Audit`):** Human-readable provenance ledger distinguishing `OBSERVED`, `INFERRED`, `RECONSTRUCTED`, `UNAVAILABLE`, and `REJECTED`, cross-modal supporting/conflicting evidence, execution timeline, and freshness-guarded exports.

---

## 4. Chart & Interaction Contract

- Every Plotly figure must include: descriptive title naming variable(s), native physical units (`bar`, `W`, `l/min`, `degC`, `mm/s`), horizontal legend spaced cleanly below axis, explicit distinction between Observed (`#EEF2F8` / `#22C55E` solid) vs. Reconstructed (`#6366F1` / `#4F8BFF` markers/dash) vs. Conformal Interval Band (`rgba(99, 102, 241, 0.18)`), missing gap markers (`connectgaps=False` + dropout shading), and horizontal threshold lines (`tau_c`, `0.50*tau_c`).
- Never plot sensors with heterogeneous physical units on an unnormalized shared Y-axis; use dimensionless train-scale normalization (`Value / sigma_train`) explicitly labelled when comparing all 14 sensors side-by-side.
