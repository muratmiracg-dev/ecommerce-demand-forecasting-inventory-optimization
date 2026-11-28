import numpy as np
import pandas as pd

from ecom_opt.forecasting import FEATURE_COLUMNS, recursive_backtest_predictions


class _ConstantModel:
    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return np.full(len(frame), 7.0)


def _history(weeks: int = 70, test_start: int = 61) -> pd.DataFrame:
    # Flat demand of 10 units, then a jump to 100 in the 10 holdout weeks.
    demand = [10.0] * (test_start - 1) + [100.0] * (weeks - test_start + 1)
    frame = pd.DataFrame(
        {"SKU": "S1", "WeekIndex": range(1, weeks + 1), "Demand": demand}
    )
    for column in FEATURE_COLUMNS:
        if column not in frame:
            frame[column] = 0.0
    return frame


def test_backtest_feeds_each_model_its_own_predictions_not_actual_demand() -> None:
    history = _history()
    predictions = recursive_backtest_predictions(history, _ConstantModel(), test_start=61)

    # A one-step test would let the moving average see the actual jump to 100 from the second
    # holdout week. The production forecast never sees future actuals, so neither may the test.
    assert np.allclose(predictions["8-Week Moving Average"], 10.0)
    assert np.allclose(predictions["Seasonal Naive"], 10.0)
    assert np.allclose(predictions["Gradient Boosting"], 7.0)
    assert len(predictions) == 10
