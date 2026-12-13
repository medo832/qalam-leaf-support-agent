"""Run an eval set through the real decide() pipeline (classifier + agent + rules).

Usage (from the project root):
    uv run python -m eval.run_evals                                  # golden set
    uv run python -m eval.run_evals holdout                          # holdout set (run rarely)
    uv run python -m eval.run_evals external                         # ChatGPT emails (run rarely)
    uv run python -m eval.run_evals golden cod-over-limit tabby-arabic   # only these cases

Gmail and the poller are not used. The agent's tools still read the knowledge base from Supabase.
"""

import sys
import time
from dataclasses import dataclass

from pydantic_ai.exceptions import ModelConnectionError, ModelHTTPError
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from app.ai.schemas import Decision
from app.decide import decide

# Groq free tier allows few tokens per minute, so run one case at a time
# and wait when the API says "too many requests" (HTTP 429).
MAX_CONCURRENCY = 1
RATE_LIMIT_WAIT_SECONDS = 60
NETWORK_WAIT_SECONDS = 15
MAX_RETRIES = 3


class DailyLimitReached(SystemExit):
    pass


def load_set(name: str) -> list[dict]:
    if name == "golden":
        from eval.golden_emails import GOLDEN_EMAILS as emails
    elif name == "holdout":
        from eval.holdout_emails import HOLDOUT_EMAILS as emails
    elif name == "external":
        try:
            from eval.external_emails import EXTERNAL_EMAILS as emails
        except ModuleNotFoundError:
            raise SystemExit("eval/external_emails.py does not exist yet.")
    else:
        raise SystemExit(f"Unknown set '{name}'. Use golden, holdout or external.")

    unlabelled = [e["name"] for e in emails if not e["section"] or not e["action"]]
    if unlabelled:
        raise SystemExit(f"These cases have no section/action label yet: {unlabelled}")
    return emails


def run_pipeline(email: str) -> Decision:
    for attempt in range(MAX_RETRIES + 1):
        try:
            return decide(email)
        except ModelHTTPError as error:
            if error.status_code != 429 or attempt == MAX_RETRIES:
                raise
            # Groq names the limit in the message: per minute can wait, per day cannot.
            if "per day" in str(error).lower() or "tpd" in str(error).lower():
                raise DailyLimitReached(
                    "Daily token limit reached. Run the remaining cases tomorrow."
                ) from error
            print(f"Rate limited, waiting {RATE_LIMIT_WAIT_SECONDS}s (retry {attempt + 1})...")
            time.sleep(RATE_LIMIT_WAIT_SECONDS)
        except ModelConnectionError as error:
            # Timeouts and dropped connections are usually short network hiccups.
            if attempt == MAX_RETRIES:
                raise
            print(f"{type(error).__name__}, waiting {NETWORK_WAIT_SECONDS}s (retry {attempt + 1})...")
            time.sleep(NETWORK_WAIT_SECONDS)
    raise RuntimeError("unreachable")


@dataclass
class SectionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.section == ctx.expected_output["section"]


@dataclass
class ActionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == ctx.expected_output["action"]


def main() -> None:
    set_name = sys.argv[1] if len(sys.argv) > 1 else "golden"
    only = set(sys.argv[2:])

    emails = load_set(set_name)
    if only:
        missing = only - {e["name"] for e in emails}
        if missing:
            raise SystemExit(f"No cases named: {sorted(missing)}")
        emails = [e for e in emails if e["name"] in only]

    dataset = Dataset(
        name=f"{set_name}-emails",
        cases=[
            Case(
                name=e["name"],
                inputs=e["email"],
                expected_output={"section": e["section"], "action": e["action"]},
            )
            for e in emails
        ],
        evaluators=[SectionMatches(), ActionMatches()],
    )

    print(f"Running {len(emails)} cases from the {set_name} set, one at a time...")
    report = dataset.evaluate_sync(run_pipeline, max_concurrency=MAX_CONCURRENCY)
    report.print(include_input=False, include_output=True, include_durations=False)

    # The average above only counts cases that finished. Say clearly when some did not.
    if report.failures:
        names = " ".join(f.name for f in report.failures)
        print(f"\n{len(report.failures)} of {len(emails)} cases did not finish, so the average "
              f"covers only {len(emails) - len(report.failures)} cases.")
        print(f"Re-run them with:\n  uv run python -m eval.run_evals {set_name} {names}")


if __name__ == "__main__":
    main()
