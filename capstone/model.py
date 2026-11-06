import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.metadata import version
from io import BytesIO
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import IsolationForest

from .contracts import FEATURES, MAX_OFFLINE_RECORDS, Contract, Event, EventId, Version, event_time_key

SEED = 42
TRANSFORM = "log1p-float32"


class Manifest(Contract):
    model_version: Version
    feature_order: list[str]
    transformation: str
    random_state: int
    packages: dict[str, str]
    threshold: float
    dataset_split_sha256: EventId
    model_sha256: EventId


def package_versions() -> dict[str, str]:
    return {
        "numpy": np.__version__, "scipy": version("scipy"),
        "scikit-learn": sklearn.__version__, "joblib": joblib.__version__,
    }


def prepare_features(records: Sequence[Event]) -> np.ndarray:
    values = [[getattr(event, name) for name in FEATURES] for event in records]
    matrix = np.asarray(values, dtype=np.float64).reshape(-1, len(FEATURES))
    return np.log1p(matrix).astype(np.float32)


@dataclass(frozen=True)
class ModelBundle:
    estimator: IsolationForest
    manifest: Manifest

    def score(self, features: np.ndarray) -> np.ndarray:
        scores = -self.estimator.score_samples(features)
        if scores.shape != (len(features),) or not np.isfinite(scores).all():
            raise ValueError("The scorer returned invalid results.")
        return scores


def select_threshold(scores: np.ndarray, labels: Sequence[bool]) -> float:
    """Maximize validation recall with FPR <= 10%; break ties toward higher thresholds."""
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives or len(scores) != len(labels) or not np.isfinite(scores).all():
        raise ValueError("Validation requires aligned, finite scores and both classes.")

    pairs = sorted(zip(scores, labels, strict=True), key=itemgetter(0), reverse=True)
    threshold = math.nextafter(float(pairs[0][0]), math.inf)
    true_positives = false_positives = best_true_positives = 0
    for score, group in groupby(pairs, key=itemgetter(0)):
        for _, is_attack in group:
            true_positives += int(is_attack)
            false_positives += int(not is_attack)
        if false_positives * 10 > negatives:
            break
        if true_positives > best_true_positives:
            threshold = float(score)
            best_true_positives = true_positives
    return threshold


def train_bundle(
    directory: Path,
    training: Sequence[Event],
    validation: Sequence[Event],
    labels: Sequence[bool],
    version: str,
) -> Manifest:
    if not training or not validation or len(training) + len(validation) > MAX_OFFLINE_RECORDS:
        raise ValueError("Offline training and validation require 1–10,000 total records, with both splits present.")
    ids = {event.event_id for event in (*training, *validation)}
    if len(ids) != len(training) + len(validation):
        raise ValueError("Training and validation event IDs must be unique and disjoint.")
    if max(event_time_key(event.event_time) for event in training) >= min(
        event_time_key(event.event_time) for event in validation
    ):
        raise ValueError("Training must end before the validation window starts.")
    estimator = IsolationForest(
        n_estimators=100, max_samples="auto", contamination="auto", random_state=SEED, n_jobs=1,
    ).fit(prepare_features(training))
    threshold = select_threshold(-estimator.score_samples(prepare_features(validation)), labels)
    split = {
        "training": [event.model_dump() for event in training],
        "validation": [event.model_dump() for event in validation],
        "validation_labels": list(labels),
    }
    split_hash = hashlib.sha256(json.dumps(split, sort_keys=True).encode("utf-8")).hexdigest()

    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temporary:
        staging = Path(temporary)
        model_file = staging / "model.joblib"
        joblib.dump(estimator, model_file)
        manifest = Manifest(
            model_version=version,
            feature_order=list(FEATURES),
            transformation=TRANSFORM,
            random_state=SEED,
            packages=package_versions(),
            threshold=threshold,
            dataset_split_sha256=split_hash,
            model_sha256=hashlib.sha256(model_file.read_bytes()).hexdigest(),
        )
        manifest_file = staging / "manifest.json"
        manifest_file.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
        model_file.replace(directory / model_file.name)
        manifest_file.replace(directory / manifest_file.name)
    return manifest


def load_bundle(directory: Path) -> ModelBundle:
    manifest = Manifest.model_validate_json((directory / "manifest.json").read_bytes())
    if (
        manifest.feature_order != list(FEATURES)
        or manifest.transformation != TRANSFORM
        or manifest.random_state != SEED
        or manifest.packages != package_versions()
    ):
        raise ValueError("The model bundle is incompatible. Rebuild it in this environment.")

    model_bytes = (directory / "model.joblib").read_bytes()
    if hashlib.sha256(model_bytes).hexdigest() != manifest.model_sha256:
        raise ValueError("The model file hash does not match the manifest.")

    # joblib can execute code during deserialization. Only load team-generated files.
    estimator = joblib.load(BytesIO(model_bytes))
    if not isinstance(estimator, IsolationForest) or estimator.n_features_in_ != len(FEATURES):
        raise ValueError("The bundle does not contain the expected fitted model.")
    return ModelBundle(estimator, manifest)
