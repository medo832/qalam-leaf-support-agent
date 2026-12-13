-- Daily counter for the public demo on Vercel, so the free model quota is not used up.

create table if not exists demo_usage (
  day date primary key,
  runs int not null default 0
);

alter table demo_usage enable row level security;
