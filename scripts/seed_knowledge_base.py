from pathlib import Path

from app import db


def parse(path: Path) -> list[tuple[str, str, str]]:
    """Split a section file into (section, title, content) rows, one per ## heading."""
    entries = []
    for block in path.read_text(encoding="utf-8").split("\n## ")[1:]:
        title, _, content = block.partition("\n")
        entries.append((path.stem, title.strip(), content.strip()))
    return entries


paths = sorted(Path("knowledge_base").glob("*.md"))
if not paths:
    raise SystemExit("No knowledge_base/*.md files found. Run this from the project root.")

# One transaction: the agent never reads a half-updated knowledge base.
with db.connect() as conn, conn.transaction():
    kept = []
    for path in paths:
        rows = parse(path)
        kept += [(section, title) for section, title, _ in rows]
        for section, title, content in rows:
            conn.execute(
                """
                insert into knowledge_base (section, title, content) values (%s, %s, %s)
                on conflict (section, title) do update
                  set content = excluded.content, updated_at = now()
                """,
                (section, title, content),
            )
        print(f"{path.stem}: {len(rows)} entries")

    # A policy deleted or renamed in the files must not stay in the database.
    for row in conn.execute("select id, section, title from knowledge_base").fetchall():
        if (row["section"], row["title"]) not in kept:
            conn.execute("delete from knowledge_base where id = %s", (row["id"],))
            print(f"Removed old entry: {row['section']} / {row['title']}")