-- Tables for the AI customer support agent (Qalam & Leaf bookstore)


-- 1) events: a ledger of every Gmail message the poller picked up and what happened to it
create table if not exists events (
  id bigint generated always as identity primary key,
  gmail_message_id text not null unique,
  status text not null default 'processing'
    check (status in ('processing', 'processed', 'skipped', 'failed')),
  attempts int not null default 1,
  error text,
  result jsonb,
  created_at timestamptz not null default now(),
  processed_at timestamptz
);

-- 2) tickets: one row per conversation (Gmail thread)
create table if not exists tickets (
  id bigint generated always as identity primary key,
  gmail_thread_id text not null unique,
  customer_email text not null,
  subject text not null default '',
  category text,
  status text not null default 'open'
    check (status in ('open', 'answered', 'escalated')),
  proposed_action text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 3) messages: every email inside a ticket, incoming ('in') or our reply ('out')
create table if not exists messages (
  id bigint generated always as identity primary key,
  ticket_id bigint not null references tickets (id) on delete cascade,
  gmail_message_id text not null unique,
  direction text not null check (direction in ('in', 'out')),
  from_address text not null,
  body text not null,
  created_at timestamptz not null default now()
);

create index if not exists messages_ticket_id_idx on messages (ticket_id);

-- 4) knowledge_base: one row per "## " entry from the knowledge_base/*.md files
create table if not exists knowledge_base (
  id bigint generated always as identity primary key,
  section text not null,
  title text not null,
  content text not null,
  updated_at timestamptz not null default now(),
  unique (section, title)
);

-- Row level security on, with no policies:
-- the public Data API cannot read these tables; our backend connects as
-- the postgres user, which bypasses RLS.
alter table events enable row level security;
alter table tickets enable row level security;
alter table messages enable row level security;
alter table knowledge_base enable row level security;
