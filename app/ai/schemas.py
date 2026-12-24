from typing import Literal

from pydantic import BaseModel, Field

Section = Literal["books", "orders-and-payment", "returns-and-refunds", "shipping", "other"]


class Classification(BaseModel):
    section: Section
    language: Literal["Arabic", "English"] = Field(description="Language of the latest customer message")
    needs_human: bool = Field(description="True when an always-escalate rule applies")
    reason: str = Field(description="One sentence explaining the classification")
    customer_name: str | None = Field(
        default=None,
        description=(
            "The customer's first name, written in the language of their latest message "
            "(transliterate it if needed), from their signature, a self-introduction, or the From name. "
            "Empty when unknown or when the From name is not a person's name."
        ),
    )


class Issue(BaseModel):
    problem: Literal[
        "torn-cover", "bent-corners", "water-damage",
        "missing-pages", "repeated-pages", "pages-out-of-order",
        "wrong-book", "wrong-edition", "wrong-language",
    ]
    order_number: str | None = Field(default=None, description="Order number, e.g. QL-48213")
    book_title: str | None = None
    isbn: str | None = Field(default=None, description="13-digit ISBN, when the customer gives it")
    days_since_delivery: int | None = None
    photo_attached: bool = Field(default=False, description="True when the customer sent a photo")


class AgentReply(BaseModel):
    action: Literal["reply", "escalate"]
    reply: str = Field(description="The email to the customer, plain text")
    reasoning: str = Field(description="Which knowledge base entries you used, and why")
    enough_information: bool = Field(
        description="True when the knowledge base covers the topic, even if you still need details from the customer"
    )
    promises_an_action: bool = Field(
        description="True when the reply promises a refund, replacement, shipment, delivery date, or phone call"
    )
    issue: Issue | None = Field(
        default=None, description="Fill in when the customer reports a damaged, defective, or wrong book"
    )


class Decision(BaseModel):
    action: Literal["reply", "escalate"]
    section: str
    reply: str
    reason: str
    proposed_action: str | None = None
    # Which step made the final call: guards, classifier, agent, output-check, rules, or decide.
    stage: str = "decide"
    language: str | None = None
    # The issue rule's step when the reply asks the customer for something first (ask-details, isbn-check).
    issue_step: str | None = None
