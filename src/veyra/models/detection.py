"""Sensor integrity detection baselines and ML models (T010)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES


def get_feature_columns(channels: tuple[str, ...] = PHYSICAL_CHANNELS) -> list[str]:
    """Return ordered 14-channel feature column names (98 features)."""
    return [f"{ch}_{suf}" for ch in channels for suf in CYCLE_FEATURE_SUFFIXES]


class StatisticalFaultDetector:
    """Interpretable per-sensor statistical z-score & missing/flatline baseline detector."""

    def __init__(self, z_threshold: float = 3.5) -> None:
        self.z_threshold = z_threshold
        self.channel_stats_: dict[str, dict[str, float]] = {}

    def fit(self, train_df: pd.DataFrame) -> StatisticalFaultDetector:
        """Fit per-channel healthy statistics on healthy training rows only."""
        healthy = train_df[train_df["fault_type"] == "healthy"]
        if healthy.empty:
            raise ValueError("No healthy training rows found for StatisticalFaultDetector.fit")

        self.channel_stats_ = {}
        for ch in PHYSICAL_CHANNELS:
            stats = {}
            for suf in ("mean", "std", "diff1_std", "half_delta"):
                vals = healthy[f"{ch}_{suf}"].to_numpy(dtype=np.float64)
                finite_vals = vals[np.isfinite(vals)]
                if finite_vals.size == 0:
                    raise ValueError(f"All-NaN healthy statistics for {ch}_{suf}")
                mu = float(np.mean(finite_vals))
                sd = float(np.std(finite_vals))
                stats[f"{suf}_mu"] = mu
                stats[f"{suf}_sd"] = max(sd, 1e-6)
            self.channel_stats_[ch] = stats
        return self

    def predict_scores(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute continuous anomaly scores in [0, 1] per sensor."""
        scores: dict[str, np.ndarray] = {}
        for ch in PHYSICAL_CHANNELS:
            st = self.channel_stats_[ch]
            mean_v = df[f"{ch}_mean"].to_numpy(dtype=np.float64)
            std_v = df[f"{ch}_std"].to_numpy(dtype=np.float64)
            diff_v = df[f"{ch}_diff1_std"].to_numpy(dtype=np.float64)
            half_v = df[f"{ch}_half_delta"].to_numpy(dtype=np.float64)

            is_missing = np.isnan(mean_v) | np.isnan(std_v) | np.isnan(diff_v) | np.isnan(half_v)
            is_flat = (std_v == 0.0) | (diff_v == 0.0)

            z_mean = (
                np.abs(np.nan_to_num(mean_v, nan=st["mean_mu"]) - st["mean_mu"]) / st["mean_sd"]
            )
            diff_clean = np.nan_to_num(diff_v, nan=st["diff1_std_mu"])
            z_diff = np.abs(diff_clean - st["diff1_std_mu"]) / st["diff1_std_sd"]
            half_clean = np.nan_to_num(half_v, nan=st["half_delta_mu"])
            z_half = np.abs(half_clean - st["half_delta_mu"]) / st["half_delta_sd"]
            max_z = np.maximum(z_mean, np.maximum(z_diff, z_half))

            # Map z-score smoothly to [0, 1); missing or flatline gets score 1.0
            score = np.clip(max_z / (2.0 * self.z_threshold), 0.0, 0.99)
            score = np.where(is_missing | is_flat, 1.0, score)
            scores[ch] = score
        return pd.DataFrame(scores, index=df.index)

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict binary fault mask (0=healthy, 1=faulty) per sensor."""
        scores_df = self.predict_scores(df)
        return (scores_df >= 0.5).astype(np.int64)


class MLSensorFaultDetector:
    """Per-sensor ML fault detector using HistGradientBoostingClassifier on 14-channel features."""

    def __init__(self, random_state: int = 20261201, threshold: float = 0.5) -> None:
        self.random_state = random_state
        self.threshold = threshold
        self.feature_cols_ = get_feature_columns()
        self.models_: dict[str, Pipeline] = {}

    def fit(self, train_df: pd.DataFrame) -> MLSensorFaultDetector:
        """Fit one binary classifier per physical sensor on training rows only."""
        x_train = train_df[self.feature_cols_].to_numpy(dtype=np.float64)
        self.models_ = {}
        for idx, ch in enumerate(PHYSICAL_CHANNELS):
            y_train = train_df[f"fault_mask_{ch}"].to_numpy(dtype=np.int64)
            pipe = Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
                    (
                        "clf",
                        HistGradientBoostingClassifier(
                            max_iter=120,
                            max_depth=6,
                            learning_rate=0.08,
                            random_state=self.random_state + idx,
                        ),
                    ),
                ]
            )
            pipe.fit(x_train, y_train)
            self.models_[ch] = pipe
        return self

    def predict_proba(self, df: pd.DataFrame) -> pd.DataFrame:
        """Return uncalibrated classifier anomaly scores in [0, 1] per physical sensor."""
        if not self.models_:
            raise RuntimeError("MLSensorFaultDetector must be fit before calling predict_proba.")
        x = df[self.feature_cols_].to_numpy(dtype=np.float64)
        probs: dict[str, np.ndarray] = {}
        for ch in PHYSICAL_CHANNELS:
            model = self.models_[ch]
            classes = list(model.named_steps["clf"].classes_)
            if 1 in classes:
                probs[ch] = model.predict_proba(x)[:, classes.index(1)]
            else:
                probs[ch] = np.zeros(len(x), dtype=np.float64)
        return pd.DataFrame(probs, index=df.index)

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict binary fault mask (0=healthy, 1=faulty) per physical sensor."""
        probs = self.predict_proba(df)
        return (probs >= self.threshold).astype(np.int64)


def evaluate_detection_predictions(
    df_eval: pd.DataFrame,
    y_pred_df: pd.DataFrame,
) -> dict:
    """Compute overall, per-sensor, and per-fault-type detection metrics."""
    per_sensor: dict[str, dict[str, float]] = {}
    all_true: list[np.ndarray] = []
    all_pred: list[np.ndarray] = []

    for ch in PHYSICAL_CHANNELS:
        y_t = df_eval[f"fault_mask_{ch}"].to_numpy(dtype=np.int64)
        y_p = y_pred_df[ch].to_numpy(dtype=np.int64)
        all_true.append(y_t)
        all_pred.append(y_p)
        per_sensor[ch] = {
            "precision": float(precision_score(y_t, y_p, zero_division=0)),
            "recall": float(recall_score(y_t, y_p, zero_division=0)),
            "f1": float(f1_score(y_t, y_p, zero_division=0)),
            "support_fault": int(y_t.sum()),
        }

    y_true_flat = np.concatenate(all_true)
    y_pred_flat = np.concatenate(all_pred)

    # Per-fault-type recall (across corrupted sensors in that fault type)
    per_fault_recall: dict[str, float] = {}
    for ftype in sorted(df_eval["fault_type"].unique().tolist()):
        sub_mask = (df_eval["fault_type"] == ftype).to_numpy()
        sub = df_eval.iloc[sub_mask]
        sub_pred = y_pred_df.iloc[sub_mask]
        yt = np.concatenate(
            [sub[f"fault_mask_{ch}"].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS]
        )
        yp = np.concatenate([sub_pred[ch].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS])
        if ftype == "healthy":
            # False alarm rate on healthy rows
            per_fault_recall["healthy_false_alarm_rate"] = float(yp.mean())
        else:
            per_fault_recall[ftype] = float(recall_score(yt, yp, zero_division=0))

    macro_f1 = float(f1_score(y_true_flat, y_pred_flat, average="macro", zero_division=0))
    return {
        "overall_precision": float(precision_score(y_true_flat, y_pred_flat, zero_division=0)),
        "overall_recall": float(recall_score(y_true_flat, y_pred_flat, zero_division=0)),
        "overall_macro_f1": macro_f1,
        "overall_fault_f1": float(f1_score(y_true_flat, y_pred_flat, zero_division=0)),
        "per_sensor": per_sensor,
        "per_fault_recall": per_fault_recall,
    }
