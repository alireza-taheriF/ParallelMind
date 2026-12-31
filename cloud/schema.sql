-- Run once as the database owner. Abort on collisions.
begin;
create schema pm_cloud;
revoke all on schema pm_cloud from public;
create role pm_cloud_worker nologin;
create table pm_cloud.jobs (
    id uuid primary key,
    request_key uuid unique not null,
    spec jsonb not null,
    state text not null default 'queued' check (state in ('queued','running','done','failed','cancelled')),
    created timestamptz not null default now(),
    updated timestamptz not null default now(),
    lease uuid, deadline timestamptz, attempts int not null default 0,
    result jsonb
);
create index pm_jobs_queue on pm_cloud.jobs(state,created);
alter table pm_cloud.jobs enable row level security;
create policy worker_access on pm_cloud.jobs for all to pm_cloud_worker
    using (true) with check (true);
grant usage on schema pm_cloud to pm_cloud_worker;
grant select,insert,update,delete on pm_cloud.jobs to pm_cloud_worker;
commit;
