import numpy as np
import pandas as pd
import joblib
from src.solve_model import fit, load, predict, metrics, chronological


def test_solve(tmp_path):
    x = pd.DataFrame({"a": np.arange(200), "b": [1, None] * 100})
    y = np.array([1, 0, 0, 1] * 50)
    assert [len(y[i]) for i in chronological(len(y))] == [120, 20, 20, 40]
    for name in ["logistic", "xgb"]:
        model = fit(x, y, name, 42)
        path = tmp_path / "model"
        joblib.dump(dict(format=1, model=model), path)
        np.testing.assert_allclose(predict(load(path)["model"], x), predict(model, x))
        assert model["pipe"][1].mean_[0] == 59.5
    assert metrics([1, 0], [1, 0])["ece"] == 0


def test_purge_labels_crossing_boundary():
    ev = pd.DataFrame({"shown": range(100), "time": np.arange(100) + 2})
    tr, tune, cal, test = chronological(100, ev)
    assert (len(tr), len(tune), len(cal), len(test)) == (58, 8, 8, 20)
    assert all(
        ev.time.iloc[a].max() < ev.shown.iloc[b].min()
        for a, b in [(tr, tune), (tune, cal), (cal, test)]
    )
