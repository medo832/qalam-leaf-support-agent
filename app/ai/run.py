from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError

MAX_TRIES = 3


def run_agent(agent: Agent, prompt: str):
    """Run an agent and return its output.

    Groq sometimes rejects the model's own answer as unreadable (HTTP 400, output_parse_failed).
    That is a random slip, so ask again. Every other error, such as a rate limit, is raised at once.
    """
    for attempt in range(1, MAX_TRIES + 1):
        try:
            return agent.run_sync(prompt).output
        except ModelHTTPError as error:
            if "output_parse_failed" not in str(error) or attempt == MAX_TRIES:
                raise
