"""Run the demo examples through the real agent once and save the results for the demo page.

    uv run python -m scripts.save_demo_runs         # only examples without a saved result
    uv run python -m scripts.save_demo_runs --all   # redo all, after changing prompts, rules or policies

Results go to public/examples.json after every example, so a stopped run continues where it ended.
Read every saved reply before you commit the file: visitors will see it.
"""

import json
import sys
import time
from datetime import date
from pathlib import Path

from pydantic_ai.exceptions import AgentRunError

from app.decide import decide
from web.server import TryResponse, build_thread

PATH = Path("public/examples.json")
WAIT_SECONDS = 30  # Groq's free tier allows few tokens per minute


def save(examples: list[dict]) -> None:
    PATH.write_text(json.dumps(examples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    examples = json.loads(PATH.read_text(encoding="utf-8"))
    if "--all" in sys.argv:
        for example in examples:
            example["saved"] = None
    todo = [example for example in examples if not example["saved"]]
    print(f"{len(todo)} of {len(examples)} examples to run")

    for index, example in enumerate(todo):
        if index:
            time.sleep(WAIT_SECONDS)
        try:
            decision = decide(build_thread(example["subject"], example["message"]))
        except AgentRunError as error:
            raise SystemExit(f"Stopped at '{example['subject']}': {error}\nRun the same command later to continue.")
        result = TryResponse(**decision.model_dump()).model_dump()
        example["saved"] = {"date": date.today().isoformat(), "result": result}
        save(examples)
        print(f"\n[{decision.action}] {example['subject']} ({decision.stage})\n{decision.reply}")
    print("\nDone.")


if __name__ == "__main__":
    main()
