import base64
import html
import re
from email.message import EmailMessage
from html.parser import HTMLParser

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
PROCESSED_LABEL = "ai-processed"
ESCALATED_LABEL = "needs-human"
ARABIC = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")


class Gmail:
    def __init__(self) -> None:
        creds = Credentials(
            token=None,
            refresh_token=settings.google_refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=SCOPES,
        )
        self.service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        self.users = self.service.users()
        self.address = self.users.getProfile(userId="me").execute()["emailAddress"]
        self.label_ids = self._ensure_labels()

    def _ensure_labels(self) -> dict[str, str]:
        labels = self.users.labels().list(userId="me").execute().get("labels", [])
        ids = {label["name"]: label["id"] for label in labels}
        for name in (PROCESSED_LABEL, ESCALATED_LABEL):
            if name not in ids:
                label = self.users.labels().create(userId="me", body={"name": name}).execute()
                ids[name] = label["id"]
        return ids

    def list_new_message_ids(self, max_results: int = 10) -> list[str]:
        response = self.users.messages().list(
            userId="me",
            q=f"in:inbox -label:{PROCESSED_LABEL}",
            maxResults=max_results,
        ).execute()
        return [message["id"] for message in response.get("messages", [])]

    def get_message(self, message_id: str) -> dict:
        return self.users.messages().get(userId="me", id=message_id, format="full").execute()

    def get_thread(self, thread_id: str) -> dict:
        return self.users.threads().get(userId="me", id=thread_id, format="full").execute()

    def add_label(self, message_id: str, name: str) -> None:
        self.users.messages().modify(
            userId="me", id=message_id, body={"addLabelIds": [self.label_ids[name]]}
        ).execute()

    def is_escalated(self, thread: dict) -> bool:
        label_id = self.label_ids[ESCALATED_LABEL]
        return any(label_id in m.get("labelIds", []) for m in thread["messages"])

    def send_reply(self, message: dict, body: str) -> dict:
        headers = get_headers(message)
        subject = headers.get("subject", "")
        reply = EmailMessage()
        reply["To"] = headers.get("reply-to") or headers["from"]
        reply["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        reply["In-Reply-To"] = headers["message-id"]
        reply["References"] = f"{headers.get('references', '')} {headers['message-id']}".strip()
        reply.set_content(body)
        reply.add_alternative(to_html(body), subtype="html")
        raw = base64.urlsafe_b64encode(reply.as_bytes()).decode()
        return self.users.messages().send(
            userId="me", body={"raw": raw, "threadId": message["threadId"]}
        ).execute()


def to_html(body: str) -> str:
    direction = "rtl" if len(ARABIC.findall(body)) > len(LATIN.findall(body)) else "ltr"
    align = "right" if direction == "rtl" else "left"
    paragraphs = "".join(
        f"<p>{html.escape(paragraph).replace(chr(10), '<br>')}</p>" for paragraph in body.split("\n\n")
    )
    return f'<div dir="{direction}" style="direction:{direction};text-align:{align}">{paragraphs}</div>'


def get_headers(message: dict) -> dict[str, str]:
    return {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}


class TextExtractor(HTMLParser):
    """Keep the visible text of an HTML email, without styles and quoted earlier messages."""

    HIDDEN = {"style", "script", "head", "title", "blockquote"}
    NEW_LINE = {"br", "p", "div", "tr", "li"}

    def __init__(self) -> None:
        super().__init__()
        self.text = ""
        self.hidden: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "body":
            self.hidden.clear()  # Some emails never close <head>.
        elif tag in self.HIDDEN:
            self.hidden.append(tag)
        elif tag in self.NEW_LINE:
            self.text += "\n"

    def handle_endtag(self, tag: str) -> None:
        if tag in self.hidden:
            # Also drops tags inside it that were never closed.
            while self.hidden.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.text += re.sub(r"\s+", " ", data)


def html_to_text(source: str) -> str:
    extractor = TextExtractor()
    extractor.feed(source)
    extractor.close()
    lines = [line.strip() for line in extractor.text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def get_body(message: dict) -> str:
    def find(part: dict, mime_type: str) -> str:
        data = part.get("body", {}).get("data")
        if part.get("mimeType") == mime_type and data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        for child in part.get("parts", []):
            if text := find(child, mime_type):
                return text
        return ""

    # The snippet is only the first few words, so use it when nothing else can be read.
    payload = message["payload"]
    return find(payload, "text/plain") or html_to_text(find(payload, "text/html")) or message.get("snippet", "")


def is_answered(thread: dict, message_id: str, own_address: str) -> bool:
    """True when we already replied to this message, or to a later one in the same thread."""
    messages = sorted(thread["messages"], key=lambda m: int(m["internalDate"]))
    position = next(i for i, m in enumerate(messages) if m["id"] == message_id)
    covering = {get_headers(m).get("message-id") for m in messages[position:]} - {None}
    return any(
        own_address.lower() in get_headers(m).get("from", "").lower()
        and get_headers(m).get("in-reply-to") in covering
        for m in messages
    )


def has_attachments(message: dict) -> bool:
    def walk(part: dict) -> bool:
        return bool(part.get("filename")) or any(walk(p) for p in part.get("parts", []))

    return walk(message["payload"])


def strip_quoted(text: str) -> str:
    """Drop the quoted earlier messages that mail clients add below a reply."""
    lines = []
    for line in text.splitlines():
        if line.startswith("On ") and line.rstrip().endswith("wrote:"):
            break
        if not line.startswith(">"):
            lines.append(line)
    return "\n".join(lines).strip()


def format_thread(thread: dict, own_address: str) -> str:
    """Render a Gmail thread as plain text, oldest message first."""
    first = get_headers(thread["messages"][0])
    parts = [f"Subject: {first.get('subject', '')}"]
    for message in thread["messages"]:
        sender = get_headers(message).get("from", "")
        role = "Qalam & Leaf support" if own_address.lower() in sender.lower() else "Customer"
        parts.append(f"{role} ({sender}):\n{strip_quoted(get_body(message))}")
    return "\n\n".join(parts)