import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import settings

# One email takes seconds, so a run that is still open after this long has died.
STALE_AFTER_MINUTES = 10


def connect() -> psycopg.Connection:
    # Strip spaces and quotes that can sneak in when the URL is pasted into a hosting dashboard.
    url = settings.database_url.strip().strip("\"'").strip()
    return psycopg.connect(url, autocommit=True, row_factory=dict_row)


def start_event(gmail_message_id: str) -> dict | None:
    """Claim a message. Returns None when it is already handled or in progress.

    A message still 'processing' long after it arrived belongs to a run that died
    (computer shut down, process killed), so it can be claimed again.
    """
    with connect() as conn:
        return conn.execute(
            """
            insert into events (gmail_message_id) values (%s)
            on conflict (gmail_message_id) do update
              set attempts = events.attempts + 1, status = 'processing', error = null
              where events.status = 'failed'
                or (events.status = 'processing'
                    and events.created_at < now() - make_interval(mins => %s))
            returning id, attempts
            """,
            (gmail_message_id, STALE_AFTER_MINUTES),
        ).fetchone()


def in_progress(gmail_message_id: str) -> bool:
    with connect() as conn:
        row = conn.execute(
            "select status from events where gmail_message_id = %s", (gmail_message_id,)
        ).fetchone()
        return row is not None and row["status"] == "processing"


def finish_event(event_id: int, status: str, result: dict) -> None:
    with connect() as conn:
        conn.execute(
            "update events set status = %s, result = %s, processed_at = now() where id = %s",
            (status, Jsonb(result), event_id),
        )


def fail_event(event_id: int, error: str) -> None:
    with connect() as conn:
        conn.execute(
            "update events set status = 'failed', error = %s where id = %s",
            (error, event_id),
        )


def upsert_ticket(gmail_thread_id: str, customer_email: str, subject: str) -> int:
    with connect() as conn:
        row = conn.execute(
            """
            insert into tickets (gmail_thread_id, customer_email, subject)
            values (%s, %s, %s)
            on conflict (gmail_thread_id) do update set updated_at = now()
            returning id
            """,
            (gmail_thread_id, customer_email, subject),
        ).fetchone()
        return row["id"]


def update_ticket(
    ticket_id: int, status: str, category: str | None = None, proposed_action: str | None = None
) -> None:
    with connect() as conn:
        conn.execute(
            """
            update tickets
            set status = %s, category = coalesce(%s, category),
                proposed_action = %s, updated_at = now()
            where id = %s
            """,
            (status, category, proposed_action, ticket_id),
        )


def save_message(
    ticket_id: int, gmail_message_id: str, direction: str, from_address: str, body: str
) -> None:
    with connect() as conn:
        conn.execute(
            """
            insert into messages (ticket_id, gmail_message_id, direction, from_address, body)
            values (%s, %s, %s, %s, %s)
            on conflict (gmail_message_id) do nothing
            """,
            (ticket_id, gmail_message_id, direction, from_address, body),
        )

def list_sections() -> list[str]:
    with connect() as conn:
        rows = conn.execute("select distinct section from knowledge_base order by section").fetchall()
        return [row["section"] for row in rows]


def get_section(section: str) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "select title, content from knowledge_base where section = %s order by id",
            (section,),
        ).fetchall()

def take_demo_slot(limit: int) -> bool:
    """Count one public demo run for today. Returns False once today's limit is reached."""
    with connect() as conn:
        row = conn.execute(
            """
            insert into demo_usage (day, runs) values (current_date, 1)
            on conflict (day) do update set runs = demo_usage.runs + 1
              where demo_usage.runs < %s
            returning runs
            """,
            (limit,),
        ).fetchone()
        return row is not None
