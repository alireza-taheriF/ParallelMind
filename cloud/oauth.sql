create table pm_cloud.oauth_grants (
  digest text primary key, kind text not null, data jsonb not null, expires timestamptz not null
);
alter table pm_cloud.oauth_grants enable row level security;
create policy gateway_access on pm_cloud.oauth_grants for all to pm_cloud_worker using(true) with check(true);
grant select,insert,delete on pm_cloud.oauth_grants to pm_cloud_worker;
