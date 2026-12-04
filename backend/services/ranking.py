"""Sourcing and Prioritization Engine implementing the weighted scoring formula."""

from __future__ import annotations

from typing import Any

from backend.schemas import WeightConfig


def rank_sourcing_options(
    candidates_with_validation: list[tuple[dict[str, Any], dict[str, Any]]],
    weights: WeightConfig | None = None,
    excluded_option_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Gate invalid options first, then score and rank valid sourcing options.

    Formula:
        Score = w_speed * Speed + w_cost * Cost + w_fit * Fit + w_reliability * Reliability
    Where:
        Speed = max(0, 1 - ETA / 48)
        Cost = Lowest valid total cost / Option total cost
        Fit = 1.0 (Exact OEM match) or 0.8 (Approved alternate)
        Reliability = supplier/branch historical on-time delivery rate
    """
    cfg = weights or WeightConfig()
    excluded = excluded_option_ids or set()

    valid_pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    rejected_options: list[dict[str, Any]] = []

    for candidate, validation in candidates_with_validation:
        opt_id = candidate["option_id"]
        if opt_id in excluded:
            rejected_options.append(
                {
                    **candidate,
                    "compatibility_status": validation["compatibility_status"],
                    "approval_reference": validation["approval_reference"],
                    "rejection_reason": "Excluded by manager rejection during previous cycle.",
                }
            )
            continue

        if not validation["is_valid_option"]:
            rejected_options.append(
                {
                    **candidate,
                    "compatibility_status": validation["compatibility_status"],
                    "approval_reference": validation["approval_reference"],
                    "rejection_reason": validation["rejection_reason"],
                }
            )
            continue

        valid_pairs.append((candidate, validation))

    if not valid_pairs:
        return [], rejected_options

    lowest_total_cost = min(c["total_cost"] for c, _ in valid_pairs if c["total_cost"] > 0)

    ranked: list[dict[str, Any]] = []
    for candidate, validation in valid_pairs:
        eta = float(candidate["eta_hours"])
        total_cost = float(candidate["total_cost"])
        reliability = max(0.0, min(1.0, float(candidate["reliability_rate"])))

        speed_score = max(0.0, min(1.0, 1.0 - (eta / 48.0)))
        cost_score = (
            max(0.0, min(1.0, lowest_total_cost / total_cost))
            if total_cost > 0
            else 1.0
        )
        fit_score = max(0.0, min(1.0, float(validation["fitment_score"])))

        final_score = (
            cfg.speed * speed_score
            + cfg.cost * cost_score
            + cfg.fit * fit_score
            + cfg.reliability * reliability
        )

        ranked.append(
            {
                **candidate,
                "compatibility_status": validation["compatibility_status"],
                "approval_reference": validation["approval_reference"],
                "speed_score": round(speed_score, 4),
                "cost_score": round(cost_score, 4),
                "fit_score": round(fit_score, 4),
                "reliability_score": round(reliability, 4),
                "final_score": round(final_score, 4),
                "final_score_2dp": round(final_score, 2),
                "speed_score_2dp": round(speed_score, 2),
                "cost_score_2dp": round(cost_score, 2),
                "fit_score_2dp": round(fit_score, 2),
                "reliability_score_2dp": round(reliability, 2),
            }
        )

    ranked.sort(
        key=lambda item: (
            -item["final_score"],
            -item["speed_score"],
            -item["fit_score"],
            item["total_cost"],
        )
    )

    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    return ranked, rejected_options
