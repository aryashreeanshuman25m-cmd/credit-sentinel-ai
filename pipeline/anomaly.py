"""A3 anomaly detection (Tracker step 5.3).

Planned: scikit-learn IsolationForest on the quarterly ratio panel (all companies),
plus robust z-scores (median / MAD) per indicator; outputs the latest-quarter anomaly
percentile (indicator FR8) and the top contributing features for the explanation panel.
"""
from ._stage import pending


def run() -> dict:
    return pending("anomaly", "5.3")
