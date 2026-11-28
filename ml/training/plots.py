"""Small matplotlib figures saved next to each trained model (and in 05_logs/) for the notebooks."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _pyplot() -> Any:
    """matplotlib is imported only when a figure is drawn: training without plots does not need it."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _save(fig: Any, paths: list[Path]) -> None:
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(p, dpi=100, bbox_inches="tight")
    _pyplot().close(fig)


def confusion(matrix: list[list[int]], labels: list[str], title: str, paths: list[Path]) -> None:
    fig, ax = _pyplot().subplots(figsize=(4.2, 3.6))
    ax.imshow(matrix, cmap="Blues")
    ax.set_xticks(range(len(labels)), labels)
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("predicted")
    ax.set_ylabel("true")
    for i, row in enumerate(matrix):
        for j, v in enumerate(row):
            ax.text(j, i, str(v), ha="center", va="center", fontsize=9)
    ax.set_title(title, fontsize=10)
    _save(fig, paths)


def calibration(
    table: list[dict[str, float]], title: str, paths: list[Path], label: str = "observed"
) -> None:
    fig, ax = _pyplot().subplots(figsize=(4.2, 4.0))
    ax.plot([0, 1], [0, 1], linestyle="--", color="#888888", linewidth=1, label="perfect")
    ax.plot(
        [r["mean_pred"] for r in table],
        [r["observed"] for r in table],
        marker="o",
        color="#2a6fdb",
        label=label,
    )
    ax.set_xlabel("predicted probability")
    ax.set_ylabel("observed rate")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(loc="upper left", fontsize=8)
    ax.set_title(title, fontsize=10)
    _save(fig, paths)


def scatter(y: list[float], p: list[float], title: str, xlabel: str, ylabel: str, paths: list[Path]) -> None:
    fig, ax = _pyplot().subplots(figsize=(4.2, 4.0))
    ax.scatter(y, p, s=4, alpha=0.35, color="#2a6fdb")
    lo, hi = min(min(y), min(p)), max(max(y), max(p))
    ax.plot([lo, hi], [lo, hi], linestyle="--", color="#888888", linewidth=1)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=10)
    _save(fig, paths)
