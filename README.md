# Qalam & Leaf: an AI email support agent for an online bookstore

An agent that reads customer emails in **Arabic and English**, answers from the store's policies,
and hands anything risky to a human. **The models propose; code decides.**

**Live demo:** [qalam-leaf-support-agent.vercel.app](https://qalam-leaf-support-agent.vercel.app) · **Evaluation:** [`EVALUATION.md`](EVALUATION.md)

## Results

| Set | Cases | Written by | Purpose | Section | Action |
| --- | --- | --- | --- | --- | --- |
| Golden | 24 (10 Arabic) | Claude, reviewed by me | tune prompts and rules | 24/24 | 24/24 |
| Holdout | 12 | Claude, reviewed by me; harder wording | detect overfitting, run once | 11/12 | 11/12 |
| External | 15 (incl. Arabizi) | ChatGPT, never saw the policies | detect author bias | 10/15 | 12/15 |

Models: `openai/gpt-oss-20b` (classifier) and `openai/gpt-oss-120b` (agent), both on Groq's free tier.

## How it works

```
Gmail ──► guards ──► classifier ──► agent ──► decide() ──► reply, or hand off to a colleague
          (Python)   (gpt-oss-20b)  (gpt-oss-120b + tools)  (Python)
```

1. **Guards** skip newsletters, auto-replies and the store's own mail, in code.
2. **Classifier** picks the policy section, the language, and whether a human is always needed.
3. **Agent** reads only the policy sections it needs through tools, and returns a structured reply.
4. **`decide()`** makes the final call: attachments, knowledge-base coverage, issue rules (`rules.py`) and promises.

### Design decisions

| Decision | Why |
| --- | --- |
| The model proposes, code decides | Rules like the 7-day damage window live in Python, not in a prompt. |
| Fixed hand-off message | The model misspelled names and dropped sign-offs in escalation notes, so code writes that message. |
| Promise check in code | On unseen emails the model invented policies and still reported `promises_an_action = false`. A validator rejects replies where *we* commit to an action; after 3 failed retries the email goes to a human. |
| Policies as data | 6 markdown files (20 entries) in Postgres. Changing the store's policies changes data, not code. |
| One rule, two layers | "One specific order's status goes to a human" lives in the classifier and in the escalation rules. |

What failed in the evals, why, and what changed: [`EVALUATION.md`](EVALUATION.md).

## Project layout

```
app/
  ai/            classifier, agent (+ promise validator), rules, schemas
  decide.py      final decision: reply or escalate
  pipeline.py    production flow: Gmail -> decide -> reply/label
  poller.py      polls the Gmail inbox
  gmail.py db.py guards.py config.py
knowledge_base/  the store's policies (markdown, seeded into Postgres)
eval/            golden, holdout and external sets + run_evals.py
web/server.py    public demo API (Vercel)
public/          demo page
supabase/        SQL migrations
scripts/         knowledge-base seed, Gmail refresh token
```

## Run it

```bash
uv sync
cp .env.example .env          # GROQ_API_KEY, DATABASE_URL, Gmail credentials
uv run python -m scripts.seed_knowledge_base
uv run python -m eval.run_evals            # golden set
uv run uvicorn web.server:app --reload     # demo page on http://localhost:8000
```

## Credits

Built while following Dave Ebbelaar's [Datalumina course](https://academy.datalumina.com/blog/how-to-build-an-ai-customer-support-agent) on AI support agents,
then adapted to a bilingual bookstore, free open models, and a larger evaluation.
