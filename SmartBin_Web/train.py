"""
Train and test the prediction model, then replay the collection policies.

The website runs this by itself on the first start (about 20-40 seconds).
Run it again after changing bins.json:

    python -m SmartBin_Web.train            the fixed date below, same numbers as the report
    python -m SmartBin_Web.train --today    the 120 days before today
"""

import argparse
import json
from datetime import date, datetime

import numpy as np

from SmartBin_Web import alerts, impact, predictor
from SmartBin_Web.config import MYT
from SmartBin_Web.registry import original
from SmartBin_Web.simulator import DAYS_AHEAD, World

REPORT_DATE = date(2026, 12, 28)        # a fixed date keeps the results repeatable
TEST_DAYS = 21
CALIBRATION_DAYS = 14


def weeks(world):
    """(start of the test weeks, end of the history) in hours."""
    until = world.hours - DAYS_AHEAD * 24               # up to the start of that day
    return until - TEST_DAYS * 24, until


def train(world=None, examples=160000, progress=print):
    world = world or World(REPORT_DATE, bins=original())
    test, until = weeks(world)
    calibration = test - CALIBRATION_DAYS * 24
    rng = np.random.default_rng(0)

    progress("Reading the fill history ...")
    history = predictor.History(world, until)
    progress("Training three models (early, expected, late) ...")
    x, y, _ = predictor.sample(history, predictor.WARM_UP, calibration, examples, rng)
    model = predictor.Model().fit(x, y)
    xc, yc, _ = predictor.sample(history, calibration, test, examples // 6, rng)
    model.calibrate(xc, yc)
    progress("Testing on three weeks the model has not seen ...")
    metrics = predictor.evaluate(model, history, test, until, rng)
    metrics["training_examples"] = len(y)
    metrics["test_from"] = world.when(test).date().isoformat()
    metrics["test_to"] = world.when(until).date().isoformat()
    metrics["importance"] = predictor.importance(model, history, test, until, rng)
    metrics["dumping"] = alerts.score_jumps(history, test, until)
    progress("Replaying four collection policies ...")
    metrics["impact"] = impact.compare(world, history, model, test, until)
    progress("Looking for the best round times ...")
    metrics["best_rounds"] = {}
    for rounds in (1, 2):
        times = impact.best_times(world, history, model, calibration, test, rounds)
        metrics["best_rounds"][str(rounds)] = impact.try_rounds(world, history, model, test, until, times)
    predictor.save(model, metrics)
    progress("Done.")
    return model, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--today", action="store_true", help="use the 120 days before today")
    day = datetime.now(MYT).date() if parser.parse_args().today else REPORT_DATE
    _, result = train(World(day, bins=original()))
    print(json.dumps(result, indent=2))
