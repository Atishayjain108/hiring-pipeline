from dataclasses import dataclass

STAGES = ["applied", "screening", "interview", "offer", "hired"]


@dataclass
class Refusal:
    code: str
    message: str


def decide(current, rejected_from, action, target=None):
    # Returns the new stage (a string) or a Refusal explaining why not.
    if action == "reject":
        if current == "rejected":
            return Refusal("already_rejected", "This application is already rejected.")
        return "rejected"

    if action == "reinstate":
        if current != "rejected":
            return Refusal(
                "not_rejected", "Only rejected applications can be reinstated."
            )
        return rejected_from

    if action == "move":
        if current == "rejected":
            return Refusal(
                "application_rejected",
                "This application is rejected. Reinstate it before moving it.",
            )
        if current == "hired":
            return Refusal(
                "terminal_stage",
                "This application is already hired, so there is no next stage.",
            )
        if target not in STAGES:
            return Refusal("unknown_stage", "Unknown stage for a move: " + str(target))
        next_stage = STAGES[STAGES.index(current) + 1]
        if target == next_stage:
            return target
        if STAGES.index(target) <= STAGES.index(current):
            return Refusal(
                "backward_not_allowed",
                "Cannot move from " + current + " back to " + target + ".",
            )
        return Refusal(
            "skip_not_allowed",
            "Cannot move from "
            + current
            + " to "
            + target
            + ": stages must be completed in order. The next stage is "
            + next_stage
            + ".",
        )

    raise ValueError("unknown action: " + str(action))
