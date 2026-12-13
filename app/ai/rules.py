from app.ai.schemas import Issue

# Problems must be reported within this many days of delivery (returns-and-refunds.md).
REPORT_WINDOW_DAYS = 7

DAMAGE = {"torn-cover", "bent-corners", "water-damage"}
PRINT_DEFECT = {"missing-pages", "repeated-pages", "pages-out-of-order"}
WRONG_ITEM = {"wrong-book", "wrong-edition", "wrong-language"}

# Steps where the reply goes to the customer, because they have to check or send something first.
CUSTOMER_STEPS = {"ask-details", "isbn-check"}


def resolve_issue(issue: Issue) -> str:
    """Decide the next step for a reported problem. The model reports, Python decides."""
    step = next_step(issue)
    if step in CUSTOMER_STEPS or step == "escalate":
        return step
    # Before a colleague sends or refunds anything, we need the order number and a photo.
    if not issue.order_number or not issue.photo_attached:
        return "ask-details"
    return step


def next_step(issue: Issue) -> str:
    # We cannot check the 7-day window without knowing when the book arrived.
    if issue.days_since_delivery is None:
        return "ask-details"
    # Late reports are not covered by the policy. A person decides, not the agent.
    if issue.days_since_delivery > REPORT_WINDOW_DAYS:
        return "escalate"

    if issue.problem in DAMAGE:
        return "send-replacement"
    if issue.problem in PRINT_DEFECT:
        # The replacement copy may come from the same faulty print run,
        # so a colleague checks a copy first and offers a refund if all copies are faulty.
        return "replace-or-refund"
    if issue.problem == "wrong-edition" and not issue.isbn:
        # Often the customer ordered the edition with a different ISBN by mistake.
        return "isbn-check"
    if issue.problem in WRONG_ITEM:
        return "exchange"

    # Anything unexpected goes to a person.
    return "escalate"
