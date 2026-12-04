"""Recommendation Agent: generates quantitative explanations for sourcing rankings."""

from __future__ import annotations

from typing import Any

from backend.models import ServiceOrder


def build_recommendation_explanation(
    order: ServiceOrder,
    ranked_options: list[dict[str, Any]],
    rejected_options: list[dict[str, Any]],
) -> str:
    """Build a transparent, data-backed explanation of the recommended sourcing option."""
    if not ranked_options:
        rejected_summary = "; ".join(
            f"{r['source_name']} ({r['candidate_part_id']}): {r['rejection_reason']}"
            for r in rejected_options
        )
        return (
            f"ESCALATION REQUIRED for {order.repair_order_id} ({order.vehicle_year} "
            f"{order.vehicle_make} {order.vehicle_model} {order.vehicle_variant}): "
            f"No valid, compatible sourcing option with sufficient stock was found. "
            f"Rejected candidates: {rejected_summary or 'None available'}. "
            f"Escalate to Inventory Manager and notify Service Advisor."
        )

    best = ranked_options[0]
    parts: list[str] = [
        (
            f"Recommended Option #{best['rank']}: {best['source_name']} ({best['source_type']}) "
            f"supplying {best['candidate_part_id']} [{best['compatibility_status']}] "
            f"with final score {best['final_score']:.2f} "
            f"(Speed {best['speed_score']:.2f}, Cost {best['cost_score']:.2f}, "
            f"Fit {best['fit_score']:.2f}, Reliability {best['reliability_score']:.2f}). "
            f"ETA: {best['eta_hours']:.1f}h, Total Cost: ${best['total_cost']:.2f} "
            f"(Part ${best['part_cost']:.2f} + {best['logistics_label']} ${best['logistics_cost']:.2f})."
        )
    ]

    if len(ranked_options) > 1:
        runner_up = ranked_options[1]
        cost_diff = best["total_cost"] - runner_up["total_cost"]
        eta_diff = runner_up["eta_hours"] - best["eta_hours"]

        if cost_diff > 0 and eta_diff > 0:
            parts.append(
                f"Although {runner_up['source_name']} (score {runner_up['final_score']:.2f}) "
                f"is ${cost_diff:.2f} cheaper (${runner_up['total_cost']:.2f} vs ${best['total_cost']:.2f}), "
                f"{best['source_name']} provides a {best['compatibility_status'].lower()} "
                f"and arrives {eta_diff:.1f} hours faster ({best['eta_hours']:.1f}h vs "
                f"{runner_up['eta_hours']:.1f}h), helping free {order.workshop_bay} sooner"
                + (" while the customer is waiting." if order.service_urgency == "Customer Waiting" else ".")
            )
        elif cost_diff < 0:
            parts.append(
                f"{best['source_name']} beats runner-up {runner_up['source_name']} "
                f"(score {runner_up['final_score']:.2f}) on both total cost "
                f"(${best['total_cost']:.2f} vs ${runner_up['total_cost']:.2f}) and weighted score."
            )
        else:
            parts.append(
                f"Ranked ahead of {runner_up['source_name']} (score {runner_up['final_score']:.2f}, "
                f"ETA {runner_up['eta_hours']:.1f}h, Total ${runner_up['total_cost']:.2f})."
            )

    if rejected_options:
        parts.append(
            f"Safety gating rejected {len(rejected_options)} option(s): "
            + "; ".join(
                f"{r['source_name']} ({r['candidate_part_id']} - {r['rejection_reason']})"
                for r in rejected_options[:3]
            )
            + "."
        )

    return " ".join(parts)
