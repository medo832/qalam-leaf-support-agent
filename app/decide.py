from pydantic_ai.exceptions import UnexpectedModelBehavior

from app.ai.agent import write_reply
from app.ai.classifier import classify
from app.ai.rules import CUSTOMER_STEPS, resolve_issue
from app.ai.schemas import Decision

# The hand-off message is the same every time, so code writes it, not a model.
ACKNOWLEDGEMENTS = {
    "English": (
        "Hello,\n\n"
        "Thank you for your message. We have received it, and a colleague will reply "
        "within one business day.\n\n"
        "Best regards,\n"
        "The Qalam & Leaf team"
    ),
    "Arabic": (
        "مرحباً،\n\n"
        "شكراً لرسالتك. لقد استلمناها، وسيرد عليك أحد زملائنا خلال يوم عمل واحد.\n\n"
        "مع خالص التحية،\n"
        "فريق قلم وورقة"
    ),
}


def clean_reply(text: str) -> str:
    """Fix formatting slips from the model: written-out "\\n" and special spaces."""
    text = text.replace("\\n", "\n")
    for space in ("\u202f", "\u00a0"):
        text = text.replace(space, " ")
    return text.strip()


def decide(thread: str, has_attachments: bool = False) -> Decision:
    """Run the AI steps for one email thread. The models propose, this function decides."""
    classification = classify(thread)

    # stage = the step that made the final call. The demo page uses it to show the path.
    def escalate(reason: str, stage: str, proposed_action: str | None = None) -> Decision:
        return Decision(
            action="escalate",
            section=classification.section,
            reply=ACKNOWLEDGEMENTS[classification.language],
            reason=reason,
            proposed_action=proposed_action,
            stage=stage,
            language=classification.language,
        )

    if has_attachments:
        return escalate("The email has attachments", "guards")
    if classification.needs_human:
        return escalate(classification.reason, "classifier")

    try:
        answer = write_reply(thread, classification.section)
    except UnexpectedModelBehavior as error:
        return escalate(f"The agent could not write a valid reply: {error}", "output-check")
    if answer.action == "escalate":
        return escalate(answer.reasoning, "agent")
    if not answer.enough_information:
        return escalate("The knowledge base does not answer this", "decide")
    step = None
    if answer.issue:
        step = resolve_issue(answer.issue)
        if step not in CUSTOMER_STEPS:
            return escalate(f"Next step: {step}", "rules", proposed_action=step)
    if answer.promises_an_action:
        return escalate("The reply promises an action", "decide")

    return Decision(
        action="reply",
        section=classification.section,
        reply=clean_reply(answer.reply),
        reason=answer.reasoning,
        stage="decide",
        language=classification.language,
        issue_step=step,
    )