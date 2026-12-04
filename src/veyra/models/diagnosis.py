"""Equipment condition diagnosis and sensor-fault separation (T013)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score
from sklearn.pipeline import Pipeline

from veyra.data.constants import PHYSICAL_CHANNELS

EQUIPMENT_TARGETS: tuple[str, ...] = ("cooler", "valve", "pump", "accumulator")


class EquipmentConditionDiagnoser:
    """Predicts hydraulic equipment condition (cooler, valve, pump, accumulator)
    from 14 physical channel means, keeping equipment diagnosis distinct from sensor health (D005).
    """

    def __init__(self, random_state: int = 20261201) -> None:
        self.random_state = random_state
        self.feature_cols_ = [f"{ch}_mean" for ch in PHYSICAL_CHANNELS]
        self.models_: dict[str, Pipeline] = {}

    def fit(self, train_healthy_df: pd.DataFrame) -> EquipmentConditionDiagnoser:
        """Fit equipment-condition classifiers on healthy training cycles only."""
        x = train_healthy_df[self.feature_cols_].to_numpy(dtype=np.float64)
        self.models_ = {}
        for idx, target in enumerate(EQUIPMENT_TARGETS):
            y = train_healthy_df[target].to_numpy(dtype=np.int64)
            pipe = Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median")),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=120,
                            max_depth=12,
                            random_state=self.random_state + idx,
                            n_jobs=1,
                        ),
                    ),
                ]
            )
            pipe.fit(x, y)
            self.models_[target] = pipe
        return self

    def predict_from_means(self, means_df: pd.DataFrame) -> pd.DataFrame:
        """Predict equipment conditions from a DataFrame with 14 physical channel means."""
        cols = (
            list(PHYSICAL_CHANNELS)
            if all(ch in means_df.columns for ch in PHYSICAL_CHANNELS)
            else self.feature_cols_
        )
        x = means_df[cols].to_numpy(dtype=np.float64)
        preds = {target: self.models_[target].predict(x) for target in EQUIPMENT_TARGETS}
        return pd.DataFrame(preds, index=means_df.index)


def evaluate_equipment_diagnosis(
    y_true_df: pd.DataFrame,
    y_pred_df: pd.DataFrame,
) -> dict[str, float]:
    """Compute Macro-F1 for each equipment target and their mean."""
    scores: dict[str, float] = {}
    for target in EQUIPMENT_TARGETS:
        scores[f"{target}_macro_f1"] = float(
            f1_score(
                y_true_df[target].to_numpy(dtype=np.int64),
                y_pred_df[target].to_numpy(dtype=np.int64),
                average="macro",
                zero_division=0,
            )
        )
    scores["mean_macro_f1"] = float(np.mean(list(scores.values())))
    return scores
