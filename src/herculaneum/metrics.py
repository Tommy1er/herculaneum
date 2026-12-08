"""Pixel-wise scores for binary ink predictions."""

from __future__ import annotations

import numpy as np


def _safe_div(num: float, den: float) -> float:
    return float(num / den) if den else 0.0


def fbeta(precision: float, recall: float, beta: float) -> float:
    """F-beta score. beta < 1 weights precision more (F0.5 was used in the
    Vesuvius Challenge ink detection competition)."""
    b2 = beta * beta
    return _safe_div((1 + b2) * precision * recall, b2 * precision + recall)


def as_binary(array: np.ndarray, name: str) -> np.ndarray:
    """Return ``array`` as bool, refusing anything that is not already binary.

    Only bool arrays and numeric arrays whose values are all 0 or 1 are
    accepted. A probability map (0.3, 0.7...) or a 0/255 image raises instead
    of being silently turned into "nonzero = True": threshold or rescale it
    explicitly first.
    """
    a = np.asarray(array)
    if a.dtype == bool:
        return a
    if not (np.issubdtype(a.dtype, np.integer) or np.issubdtype(a.dtype, np.floating)):
        raise TypeError(f"{name}: expected a bool or numeric array, got dtype {a.dtype}")
    bad = (a != 0) & (a != 1)
    if bad.any():
        examples = np.unique(a[bad])[:5].tolist()
        raise ValueError(
            f"{name}: values must be 0/1 or bool, found {examples}; "
            "threshold probabilities or rescale 0/255 masks before scoring"
        )
    return a.astype(bool)


def binary_scores(
    pred: np.ndarray,
    target: np.ndarray,
    valid: np.ndarray | None = None,
) -> dict[str, float]:
    """Compare a binary prediction to a binary reference mask.

    Args:
        pred: predicted ink mask (bool or 0/1), any shape.
        target: reference ink mask (bool or 0/1), same shape as ``pred``.
        valid: optional mask (bool or 0/1) of pixels to score, e.g. annotated
            papyrus only. Pixels where ``valid`` is False are ignored.

    Raises:
        ValueError: on shape mismatch or non-binary values (see ``as_binary``).

    Returns:
        Counts (tp, fp, fn, tn) and precision, recall, f1, f05.
    """
    pred = as_binary(pred, "pred")
    target = as_binary(target, "target")
    if pred.shape != target.shape:
        raise ValueError(f"shape mismatch: pred {pred.shape} vs target {target.shape}")
    if valid is None:
        valid = np.ones(pred.shape, dtype=bool)
    else:
        valid = as_binary(valid, "valid")
        if valid.shape != pred.shape:
            raise ValueError(f"shape mismatch: valid {valid.shape} vs pred {pred.shape}")

    p, t = pred[valid], target[valid]
    tp = int(np.count_nonzero(p & t))
    fp = int(np.count_nonzero(p & ~t))
    fn = int(np.count_nonzero(~p & t))
    tn = int(np.count_nonzero(~p & ~t))

    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": fbeta(precision, recall, 1.0),
        "f05": fbeta(precision, recall, 0.5),
    }


def _as_bool_mask(x, name: str) -> np.ndarray:
    """Convert an input to a boolean mask, or raise an explicit error.

    Accepts: booleans, integers containing only 0/1, floats containing only
    0.0/1.0 (an arbitrary probability map is rejected with a message that
    asks to binarize it first).
    """
    a = np.asarray(x)
    if a.dtype == bool:
        return a
    if np.issubdtype(a.dtype, np.integer):
        values = set(np.unique(a).tolist())
        if values <= {0, 1}:
            return a != 0
        raise ValueError(
            f"{name}: integer mask containing {sorted(values)}; "
            "only 0/1 values are accepted."
        )
    if np.issubdtype(a.dtype, np.floating):
        if np.isnan(a).any():
            raise ValueError(f"{name}: NaN is not allowed in a binary mask.")
        if a.size and not np.all((a == 0.0) | (a == 1.0)):
            raise ValueError(
                f"{name}: non-binary float mask (values other than 0/1). "
                "If this is a probability map, binarize it first, or use "
                "average_precision for a threshold-free metric."
            )
        return a != 0.0
    raise TypeError(f"{name}: unsupported dtype ({a.dtype}).")


def _check_score(score, shape: tuple) -> np.ndarray:
    """Check that a score map is finite and has the expected shape."""
    s = np.asarray(score, dtype=np.float64)
    if s.shape != tuple(shape):
        raise ValueError(
            f"score: shape {s.shape} incompatible with the reference {tuple(shape)}."
        )
    if not np.isfinite(s).all():
        raise ValueError(
            "score: contains NaN or inf; fix the map upstream rather than "
            "letting the error propagate into the metrics."
        )
    return s


def average_precision(y_true: np.ndarray, score: np.ndarray) -> float:
    """Average precision (AP) of a score map, without choosing a threshold.

    AP = mean of the precision at the rank of every reference positive,
    scores sorted in decreasing order. Multidimensional arrays are flattened
    (the ranking is global, not per axis). Ties are broken by index order
    (stable ``argsort``): a standard approximation to keep in mind on heavily
    quantized score maps.

    Raises ``ValueError`` if ``y_true`` contains no positive (AP undefined) —
    never a silent default value.

    Imported from the GLM prototype (issue #3); algorithm kept verbatim so
    the announced numbers stay reproducible.
    """
    t = _as_bool_mask(y_true, "y_true")
    s = _check_score(score, t.shape)
    n_pos = int(np.count_nonzero(t))
    if n_pos == 0:
        raise ValueError(
            "average_precision: y_true contains no positive — AP is "
            "undefined. Check the reference or use another metric."
        )
    order = np.argsort(-s.ravel(), kind="stable")
    classes = t.ravel()[order]
    cum_tp = np.cumsum(classes)
    ranks = np.arange(1, classes.size + 1)
    precision_per_rank = cum_tp / ranks
    return float(precision_per_rank[classes].sum() / n_pos)


def average_precision_tied(y_true: np.ndarray, score: np.ndarray) -> float:
    """Average precision that does not depend on pixel order when scores tie.

    ``average_precision`` breaks ties by index order: on quantized maps
    (uint8 layers, clipped GLM scores) the result then depends on where the
    ink sits in the raster, not only on the scores. Here every group of equal
    scores is taken or left as a whole, as in the usual step-wise definition
    AP = sum over distinct thresholds of precision x recall increment
    (the convention of scikit-learn's ``average_precision_score``).
    Without ties both functions give the same value.
    """
    t = _as_bool_mask(y_true, "y_true")
    s = _check_score(score, t.shape)
    n_pos = int(np.count_nonzero(t))
    if n_pos == 0:
        raise ValueError(
            "average_precision_tied: y_true contains no positive — AP is "
            "undefined. Check the reference or use another metric."
        )
    order = np.argsort(-s.ravel(), kind="stable")
    s_sorted, t_sorted = s.ravel()[order], t.ravel()[order]
    last = np.r_[np.flatnonzero(np.diff(s_sorted)), s_sorted.size - 1]  # end of each tie group
    tp = np.cumsum(t_sorted)[last]
    precision = tp / (last + 1)
    recall_step = np.diff(np.r_[0, tp]) / n_pos
    return float(np.sum(precision * recall_step))
