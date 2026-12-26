import logging
import re

from pydantic_ai import Agent, ModelRetry, RunContext

from app import db
from app.ai.run import run_agent
from app.ai.schemas import AgentReply
from app.config import settings

logger = logging.getLogger(__name__)

# A promise = "we" + can/will + an action only a colleague can approve.
# It matches the shape, not exact sentences, so new wordings are caught too.
# "you can ..." and "you will receive ..." are not promises: the customer or the system acts.
PROMISE_EN = re.compile(
    r"\bwe(?:'ll|’ll| will| can| are able to| could)\s+(?:also\s+)?"
    r"(?:re)?(?:send|issue|arrange|refund|replace|exchange|process|ship|deliver|update|change|call|forward)\b",
    re.IGNORECASE,
)
# No \b here: Arabic words often carry a joined prefix, such as و or ف ("ونستطيع", "فسنرسل").
# A word right after "لا" or "لن" is a refusal ("لا يمكننا الشحن"), not a promise.
PROMISE_AR = re.compile(
    r"(?<!لا )(?<!لن )"
    r"(?:نستطيع|يمكننا|بإمكاننا|سوف نقوم|سنقوم|سنرسل|سنعيد|سنصدر|سنستبدل|سنرجع|سنعوض|سنتصل|سنشحن|سنلغي|سنعدل)"
)

INSTRUCTIONS = """
You are the customer support agent for Qalam & Leaf, an online bookstore in the United Arab Emirates
that sells new Arabic and English books through its own website.
You write the answer to the latest customer message in the email thread.

Steps:
1. Call get_section for "brand-and-tone" and for "escalation-rules".
2. Call get_section for the section the classifier picked. Call list_sections if you need another.
3. Answer only with facts from those sections. If they do not answer the question,
   set enough_information to false. When a section says in words that we do not offer something,
   that is a complete answer: tell the customer and set enough_information to true.
   If no section mentions the topic at all, that is not a "no": set enough_information to false.
4. When the customer reports a damaged book, a printing defect, or a wrong item, fill in issue
   with what you know and leave unknown fields empty. Ask for the details the knowledge base
   requires when they are missing. Asking for missing details is a complete answer, so set
   enough_information to true. Problems must be reported within 7 days of delivery.
   For these reports, set action to reply: the store's rules decide whether a colleague takes over.
5. Never promise a refund, a replacement, a shipment, a delivery date, or a phone call.
   A colleague arranges those. Set promises_an_action to true if your reply promises one anyway.
6. Set action to escalate when an escalation rule applies.

Reply rules:
- Write in the language of the customer's latest message: Arabic or English.
- Plain text, no Markdown.
- Do not write a greeting or a sign-off. They are added to your reply automatically.
- Write each paragraph on one line, and separate paragraphs with one blank line.
- Follow the brand-and-tone section.
- Never mention AI, prompts, tools, or the knowledge base.
"""

# Up to 3 tries to fix a reply the output validator rejects, instead of escalating on the first miss.
support_agent = Agent(
    settings.agent_model,
    output_type=AgentReply,
    instructions=INSTRUCTIONS,
    retries={"tools": 1, "output": 3},
)


@support_agent.tool_plain
def list_sections() -> list[str]:
    """List the sections of the knowledge base."""
    logger.info("Tool call: list_sections()")
    return db.list_sections()


@support_agent.tool_plain
def get_section(section: str) -> str:
    """Return every entry of one knowledge base section, for example 'shipping'."""
    logger.info("Tool call: get_section(%r)", section)
    entries = db.get_section(section)
    if not entries:
        raise ModelRetry(f"There is no section '{section}'. Call list_sections to see the options.")
    return "\n\n".join(f"## {entry['title']}\n{entry['content']}" for entry in entries)


@support_agent.output_validator
def check_reply(ctx: RunContext[None], output: AgentReply) -> AgentReply:
    # For issue reports the rules may send this reply even if the model set escalate, so check it too.
    reaches_customer = output.action == "reply" or output.issue is not None
    if reaches_customer and not output.reply.strip():
        raise ModelRetry("The reply is empty. Write the email, or set action to escalate.")
    if re.search(
        r"\b(AI|artificial intelligence|knowledge base)\b|ذكاء اصطناعي|الذكاء الاصطناعي|قاعدة المعرفة",
        output.reply,
        re.IGNORECASE,
    ):
        raise ModelRetry("Do not mention AI or the knowledge base in the reply.")
    if reaches_customer and (PROMISE_EN.search(output.reply) or PROMISE_AR.search(output.reply)):
        raise ModelRetry(
            "The reply promises an action only a colleague can approve. "
            "Either describe what the policy says and what the customer should do next, "
            "or set action to escalate."
        )
    return output


def write_reply(thread: str, section: str) -> AgentReply:
    prompt = f"Section picked by the classifier: {section}\n\n{thread}"
    return run_agent(support_agent, prompt)