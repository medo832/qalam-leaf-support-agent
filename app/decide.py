import re

from pydantic_ai.exceptions import UnexpectedModelBehavior

from app.ai.agent import write_reply
from app.ai.classifier import classify
from app.ai.rules import CUSTOMER_STEPS, resolve_issue
from app.ai.schemas import Classification, Decision

# The hand-off message is the same every time, so code writes it, not a model.
ACKNOWLEDGEMENTS = {
    "English": (
        "Thank you for your message. We have received it, and a colleague will reply "
        "within one business day."
    ),
    "Arabic": "شكراً لرسالتك. لقد استلمناها، وسيرد عليك أحد زملائنا خلال يوم عمل واحد.",
}

GREETINGS = {"English": ("Hi {name},", "Hello,"), "Arabic": ("أهلاً {name}،", "مرحباً،")}
SIGN_OFFS = {
    "English": "Best regards,\nThe Qalam & Leaf team",
    "Arabic": "مع خالص التحية،\nفريق قلم وورقة",
}

GREETING_LINE = re.compile(
    r"^(hi|hello|hey|dear|good (morning|afternoon|evening)|مرحب|أهل|اهل|عزيز|السلام)", re.IGNORECASE
)
SIGN_OFF_LINE = re.compile(r"regards|sincerely|qalam & leaf|التحية|تحياتي|قلم وورقة", re.IGNORECASE)
LIST_ITEM = re.compile(r"^([-•*]|\d+[.)])\s")


def clean_reply(text: str) -> str:
    """Fix formatting slips from the model and drop its own greeting and sign-off."""
    text = text.replace("\\n", "\n")
    for space in ("\u202f", "\u00a0"):
        text = text.replace(space, " ")

    lines = [line.strip() for line in text.strip().splitlines()]
    while lines and (not lines[0] or (len(lines[0]) < 40 and GREETING_LINE.match(lines[0]))):
        lines.pop(0)
    while lines and (not lines[-1] or (len(lines[-1]) < 40 and SIGN_OFF_LINE.search(lines[-1]))):
        lines.pop()

    paragraphs = []
    for block in re.split(r"\n{2,}", "\n".join(lines)):
        paragraph = ""
        for line in filter(None, block.splitlines()):
            separator = "\n" if LIST_ITEM.match(line) else " "
            paragraph = f"{paragraph}{separator}{line}" if paragraph else line
        if paragraph:
            paragraphs.append(paragraph)
    return "\n\n".join(paragraphs)


def compose(body: str, classification: Classification) -> str:
    name = (classification.customer_name or "").strip()
    template, fallback = GREETINGS[classification.language]
    greeting = template.format(name=name) if 0 < len(name) <= 30 and "@" not in name else fallback
    return f"{greeting}\n\n{body}\n\n{SIGN_OFFS[classification.language]}"


def decide(thread: str, has_attachments: bool = False) -> Decision:
    """Run the AI steps for one email thread. The models propose, this function decides."""
    classification = classify(thread)

    # stage = the step that made the final call. The demo page uses it to show the path.
    def escalate(reason: str, stage: str, proposed_action: str | None = None) -> Decision:
        return Decision(
            action="escalate",
            section=classification.section,
            reply=compose(ACKNOWLEDGEMENTS[classification.language], classification),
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
    step = None
    if answer.issue:
        # Damaged, defective or wrong books: rules.py decides the next step, not the model's action.
        step = resolve_issue(answer.issue)
        if step not in CUSTOMER_STEPS:
            return escalate(f"Next step: {step}", "rules", proposed_action=step)
    elif answer.action == "escalate":
        return escalate(answer.reasoning, "agent")
    if not answer.enough_information:
        return escalate("The knowledge base does not answer this", "decide")
    if answer.promises_an_action:
        return escalate("The reply promises an action", "decide")

    return Decision(
        action="reply",
        section=classification.section,
        reply=compose(clean_reply(answer.reply), classification),
        reason=answer.reasoning,
        stage="decide",
        language=classification.language,
        issue_step=step,
    )