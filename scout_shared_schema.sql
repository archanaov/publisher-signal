-- Scout single-authority v1; no credentials or production data.
create schema scout_private;
revoke all on schema scout_private from public, anon, authenticated, service_role;
grant usage on schema scout_private to service_role;
create table scout_private.control (
  singleton boolean primary key default true check (singleton),
  initialized boolean not null default false,
  enabled boolean not null default false check (not enabled or initialized),
  checkpoint_version bigint not null default 0 check(checkpoint_version >= 0),
  generation bigint not null default 0 check(generation >= 0),
  token uuid,
  owner_id uuid,
  operation text check(operation in ('run','edit')),
  lease_until timestamptz,
  last_run_started timestamptz,
  last_run_finished timestamptz,
  last_run_outcome text check(last_run_outcome in ('running','completed','failed','aborted','expired')),
  check ((token is null and owner_id is null and operation is null and lease_until is null)
      or (token is not null and owner_id is not null and operation is not null and lease_until is not null))
);
insert into scout_private.control(singleton) values(true);
create table scout_private.checkpoint (
  key text primary key,
  value jsonb not null,
  bytes integer not null check(bytes between 2 and 5500000)
);
create table scout_private.attempt (
  id uuid primary key default gen_random_uuid(),
  charged_at timestamptz not null,
  generation bigint,
  token uuid,
  host text,
  legacy boolean not null default false,
  check ((legacy and token is null and generation is null)
      or (not legacy and generation is not null and token is not null and host is not null))
);
create index scout_attempt_time_idx on scout_private.attempt(charged_at);
create index scout_attempt_host_time_idx on scout_private.attempt(host, charged_at);
create index scout_attempt_generation_idx on scout_private.attempt(generation) where generation is not null;
create table scout_private.cooldown (
  host text primary key,
  until_at timestamptz not null
);

alter table scout_private.control enable row level security;
alter table scout_private.checkpoint enable row level security;
alter table scout_private.attempt enable row level security;
alter table scout_private.cooldown enable row level security;
revoke all on all tables in schema scout_private from public, anon, authenticated, service_role;
grant select on scout_private.control to service_role;
grant update(initialized,checkpoint_version,generation,token,owner_id,operation,lease_until,last_run_started,last_run_finished,last_run_outcome) on scout_private.control to service_role;
grant select,insert,update on scout_private.checkpoint to service_role;
grant select,insert on scout_private.attempt to service_role;
grant select,insert,update on scout_private.cooldown to service_role;

create function scout_private.valid_host(h text) returns boolean
language sql immutable strict security invoker set search_path = ''
as $$ select length(h)<=253
 and h ~ '^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$'
 and h !~ '\.(local|internal|localhost|arpa)$' $$;

create function scout_private.epoch(t timestamptz) returns double precision
language sql immutable strict security invoker set search_path=''
as $$ select extract(epoch from t)::double precision $$;

-- Only exact state keys; reject private BA/external feed/network-ledger duplicates.
-- A patch is an object envelope, not an authoritative client-supplied ledger.
create function scout_private.patch(p jsonb) returns boolean
language plpgsql volatile security invoker set search_path=''
as $$
declare k text; v jsonb; n integer; total bigint; changed boolean:=false;
begin
  if p is null or jsonb_typeof(p) <> 'object' or not p ? 'scout_state'
      or (p - 'scout_state') <> '{}'::jsonb or jsonb_typeof(p->'scout_state') <> 'object'
  then raise exception 'invalid checkpoint envelope'; end if;
  if (select count(*) from jsonb_object_keys(p->'scout_state')) > 200 then
     raise exception 'checkpoint too many keys'; end if;
  for k,v in select e.key,e.value from jsonb_each(p->'scout_state') e loop
    if k in ('watches','cards','job_watches','news_watches','chart_countries','queued_seller_links','discovery_watches','suppressed_publishers')
       or k ~ '^(news|discover):[a-f0-9]{24}$' then
      if jsonb_typeof(v) <> 'array' then raise exception 'invalid checkpoint value type'; end if;
    elsif k in ('apps','attempts','aux_attempts','last_run','completed_leads')
       or k ~ '^feed:[a-f0-9]{24}$' or k ~ '^chart:[a-z]{2}$' or k ~ '^jobs:[A-Za-z0-9_-]{1,75}$' then
      if jsonb_typeof(v) <> 'object' then raise exception 'invalid checkpoint value type'; end if;
    else raise exception 'unknown checkpoint key'; end if;
    n:=octet_length(v::text);
    if n>5500000 then raise exception 'checkpoint value too large'; end if;
    insert into scout_private.checkpoint(key,value,bytes) values(k,v,n)
      on conflict(key) do update set value=excluded.value,bytes=excluded.bytes
      where scout_private.checkpoint.value is distinct from excluded.value;
    if found then changed:=true; end if;
  end loop;
  select coalesce(sum(bytes),0) into total from scout_private.checkpoint;
  if total>32000000 or (select count(*) from scout_private.checkpoint)>200 then
    raise exception 'total checkpoint too large'; end if;
  return changed;
end $$;

-- One stable read snapshot; never reveal live bearer lease token.
create function scout_private.read_state(include_checkpoint boolean) returns jsonb
language sql stable security invoker set search_path=''
as $$
  with t as (select statement_timestamp() as at),
  a as (select host, charged_at from scout_private.attempt,t where charged_at>t.at-interval '24 hours'),
  known as (select host,jsonb_agg(scout_private.epoch(charged_at) order by charged_at) as arr from a where host is not null group by host),
  limits as (
     select coalesce(k.host,c.host) as host, coalesce(k.arr,'[]'::jsonb) as arr,
       coalesce(scout_private.epoch(c.until_at),0) as until_epoch
     from known k full join (select x.* from scout_private.cooldown x,t where x.until_at>t.at) c on k.host=c.host
  )
  select jsonb_build_object(
     'status',case when not s.enabled then 'disabled' when s.token is null then 'idle'
          when s.lease_until<=t.at then 'lease_expired' when s.operation='run' then 'running' else 'editing' end,
     'initialized',s.initialized,'enabled',s.enabled,'checkpoint_version',s.checkpoint_version,
     'generation',s.generation,'operation',s.operation,'lease_until',scout_private.epoch(s.lease_until),
     'last_run_started',scout_private.epoch(s.last_run_started),'last_run_finished',scout_private.epoch(s.last_run_finished),
     'last_run_outcome',s.last_run_outcome,'server_time',scout_private.epoch(t.at),
     'quota',(select count(*) from a),'global_cap',300,'run_cap',60,'host_cap',30,
     'legacy_unknown',(select count(*) from a where host is null),
     'budget',coalesce((select jsonb_agg(scout_private.epoch(charged_at) order by charged_at) from a),'[]'::jsonb),
     'network_limits',coalesce((select jsonb_object_agg(host,jsonb_build_object('attempts',arr,'until',until_epoch)) from limits),'{}'::jsonb)
   ) || case when include_checkpoint then jsonb_build_object('checkpoint',jsonb_build_object('scout_state',
      coalesce((select jsonb_object_agg(key,value) from scout_private.checkpoint),'{}'::jsonb))) else '{}'::jsonb end
  from scout_private.control s,t where s.singleton
$$;
create function public.scout_status() returns jsonb
language sql stable security invoker set search_path=''
as $$ select scout_private.read_state(false) $$;
create function public.scout_read() returns jsonb
language sql stable security invoker set search_path=''
as $$ select scout_private.read_state(true) $$;

-- Claim takes a row lock; all writes check the same lease and fence.
create function public.scout_claim(p_owner uuid,p_kind text) returns jsonb
language plpgsql volatile security invoker set search_path=''
as $$
declare s scout_private.control%rowtype; t timestamptz; n integer; tok uuid;
begin
 if p_owner is null or p_kind is null or p_kind not in ('run','edit') then raise exception 'invalid claim'; end if;
 select * into strict s from scout_private.control where singleton for update;
 t:=clock_timestamp();
 if not s.enabled then return jsonb_build_object('status','disabled'); end if;
 if s.token is not null and s.lease_until>t then
   return jsonb_build_object('status','already_running','operation',s.operation,'lease_until',scout_private.epoch(s.lease_until));
 end if;
 if s.token is not null and s.operation='run' then
   update scout_private.control set last_run_outcome='expired',last_run_finished=t where singleton;
 end if;
 if p_kind='run' then
   select count(*) into n from scout_private.attempt where charged_at>t-interval '24 hours';
   if n>=300 then
     return jsonb_build_object('status','quota_exhausted','quota',n,'global_cap',300);
   end if;
 end if;
 tok:=gen_random_uuid();
 update scout_private.control set generation=generation+1,token=tok,owner_id=p_owner,operation=p_kind,
  lease_until=t+interval '10 minutes',
  last_run_started=case when p_kind='run' then t else last_run_started end,
  last_run_finished=case when p_kind='run' then null else last_run_finished end,
  last_run_outcome=case when p_kind='run' then 'running' else last_run_outcome end
 where singleton;
 return scout_private.read_state(true)||jsonb_build_object('status','claimed','token',tok);
end $$;

-- A permit is consumed before IO; uncertain transport is never retried with the
-- same permit. Old unknown-host entries also count against host cap.
create function public.scout_precharge(p_token uuid,p_generation bigint,p_host text,p_checkpoint jsonb,p_checkpoint_version bigint) returns jsonb
language plpgsql volatile security invoker set search_path=''
as $$
declare s scout_private.control%rowtype; t timestamptz; n integer; nr integer; nh integer; eligible timestamptz; a uuid; v bigint; changed boolean;
begin
 if not coalesce(scout_private.valid_host(p_host),false) then raise exception 'invalid host'; end if;
 select * into strict s from scout_private.control where singleton for update;
 t:=clock_timestamp();
 if not s.enabled then return jsonb_build_object('status','disabled'); end if;
 if p_token is null or p_generation is null or s.token is distinct from p_token or s.generation<>p_generation or s.lease_until<=t or s.operation<>'run' then
   return jsonb_build_object('status','stale_lease'); end if;
 if p_checkpoint_version is distinct from s.checkpoint_version then
   return jsonb_build_object('status','version_conflict','checkpoint_version',s.checkpoint_version); end if;

 select until_at into eligible from scout_private.cooldown where host=p_host and until_at>t;
 if found then return jsonb_build_object('status','cooldown','retry_seconds',ceil(extract(epoch from eligible-t))::bigint); end if;
 select count(*) into n from scout_private.attempt where charged_at>t-interval '24 hours';
 if n>=300 then
   select charged_at+interval '24 hours' into eligible from scout_private.attempt
     where charged_at>t-interval '24 hours' order by charged_at desc offset 299 limit 1;
   return jsonb_build_object('status','quota_exhausted','quota',n,'retry_seconds',ceil(extract(epoch from eligible-t))::bigint);
 end if;
 select count(*) into nr from scout_private.attempt where generation=p_generation;
 if nr>=60 then return jsonb_build_object('status','run_cap','run_count',nr); end if;
 select count(*) into nh from scout_private.attempt where (host=p_host or host is null) and charged_at>t-interval '24 hours';
 if nh>=30 then
   select charged_at+interval '24 hours' into eligible from scout_private.attempt where (host=p_host or host is null)
      and charged_at>t-interval '24 hours' order by charged_at desc offset 29 limit 1;
   return jsonb_build_object('status','host_cap','host_count',nh,'retry_seconds',ceil(extract(epoch from eligible-t))::bigint);
 end if;
 select max(charged_at)+interval '4 seconds' into eligible from scout_private.attempt where host=p_host and charged_at>t-interval '24 hours';
 if eligible>t then return jsonb_build_object('status','pace','retry_seconds',ceil(extract(epoch from eligible-t))::bigint); end if;
 changed:=scout_private.patch(p_checkpoint);
 t:=clock_timestamp();
 -- Recheck lease after potentially expensive checkpoint validation; a slow
 -- transaction may reject, rolling back patch too.
 if s.lease_until<=t then raise exception 'lease expired during checkpoint'; end if;
 insert into scout_private.attempt(charged_at,generation,token,host) values(t,p_generation,p_token,p_host) returning id into a;
 update scout_private.control set lease_until=t+interval '10 minutes',checkpoint_version=checkpoint_version+case when changed then 1 else 0 end
 where singleton returning checkpoint_version into v;
 return jsonb_build_object('status','charged','attempt_id',a,'attempted_at',scout_private.epoch(t),'checkpoint_version',v,'quota',n+1,'run_count',nr+1,'host_count',nh+1);
end $$;

create function public.scout_save(p_token uuid,p_generation bigint,p_checkpoint jsonb,p_checkpoint_version bigint) returns jsonb
language plpgsql volatile security invoker set search_path=''
as $$
declare s scout_private.control%rowtype; t timestamptz; v bigint; changed boolean;
begin
 select * into strict s from scout_private.control where singleton for update;
 t:=clock_timestamp();
 if not s.enabled then return jsonb_build_object('status','disabled'); end if;
 if p_token is null or p_generation is null or s.token is distinct from p_token or s.generation<>p_generation or s.lease_until<=t then
    return jsonb_build_object('status','stale_lease'); end if;
 if p_checkpoint_version is distinct from s.checkpoint_version then return jsonb_build_object('status','version_conflict','checkpoint_version',s.checkpoint_version); end if;
 changed:=scout_private.patch(p_checkpoint);t:=clock_timestamp();
 if s.lease_until<=t then raise exception 'lease expired during checkpoint'; end if;
 update scout_private.control set checkpoint_version=checkpoint_version+case when changed then 1 else 0 end,lease_until=t+interval '10 minutes'
 where singleton returning checkpoint_version into v;
 return jsonb_build_object('status','saved','checkpoint_version',v);
end $$;

create function public.scout_finish(p_token uuid,p_generation bigint,p_checkpoint jsonb,p_checkpoint_version bigint,p_outcome text) returns jsonb
language plpgsql volatile security invoker set search_path=''
as $$
declare s scout_private.control%rowtype; t timestamptz; v bigint; changed boolean;
begin
 if p_outcome is null or p_outcome not in ('completed','failed','aborted') then raise exception 'invalid outcome'; end if;
 select * into strict s from scout_private.control where singleton for update;
 t:=clock_timestamp();
 if not s.enabled then return jsonb_build_object('status','disabled'); end if;
 if p_token is null or p_generation is null or s.token is distinct from p_token or s.generation<>p_generation or s.lease_until<=t then
    return jsonb_build_object('status','stale_lease'); end if;
 if p_checkpoint_version is distinct from s.checkpoint_version then return jsonb_build_object('status','version_conflict','checkpoint_version',s.checkpoint_version); end if;
 changed:=scout_private.patch(p_checkpoint);t:=clock_timestamp();
 if s.lease_until<=t then raise exception 'lease expired during checkpoint'; end if;
 update scout_private.control set checkpoint_version=checkpoint_version+case when changed then 1 else 0 end,
      token=null,owner_id=null,operation=null,lease_until=null,
      last_run_finished=case when s.operation='run' then t else last_run_finished end,
      last_run_outcome=case when s.operation='run' then p_outcome else last_run_outcome end
 where singleton returning checkpoint_version into v;
 return jsonb_build_object('status','finished','outcome',p_outcome,'checkpoint_version',v);
end $$;

-- A delayed response may extend safety blocking if it references a prior real
-- charged attempt; it cannot change run owner, counters or any checkpoint.
create function public.scout_cooldown(p_attempt_id uuid,p_token uuid,p_generation bigint,p_retry_seconds integer) returns jsonb
language plpgsql volatile security invoker set search_path=''
as $$
declare h text; t timestamptz; untilv timestamptz;
begin
 if p_retry_seconds is null or p_retry_seconds<0 then raise exception 'invalid retry duration'; end if;
 perform 1 from scout_private.control where singleton for update;
 select host into h from scout_private.attempt where id=p_attempt_id and token=p_token and generation=p_generation and not legacy;
 if h is null then return jsonb_build_object('status','unknown_attempt'); end if;
 t:=clock_timestamp();
 untilv:=t+make_interval(secs=>greatest(86400,p_retry_seconds)::double precision);
 insert into scout_private.cooldown(host,until_at) values(h,untilv)
 on conflict(host) do update set until_at=greatest(scout_private.cooldown.until_at,excluded.until_at)
 returning until_at into untilv;
 return jsonb_build_object('status','blocked','host',h,'until',scout_private.epoch(untilv),'retry_seconds',ceil(extract(epoch from untilv-t))::bigint);
end $$;

-- One-time import. Leaves authority disabled pending reconciliation and cutover.
-- Expected count is exact supplied attempt row count, not a caller-claimed new total.
create function public.scout_bootstrap(p_checkpoint jsonb,p_legacy jsonb,p_host_cooldowns jsonb,p_expected_count integer) returns jsonb
language plpgsql volatile security invoker set search_path=''
as $$
declare s scout_private.control%rowtype; rowv jsonb; h text; ev jsonb; t timestamptz; sec double precision; changed boolean; n integer;
begin
 select * into strict s from scout_private.control where singleton for update;
 t:=clock_timestamp();
 if s.enabled or s.initialized then return jsonb_build_object('status','already_initialized'); end if;
 if s.token is not null or exists(select 1 from scout_private.attempt) or exists(select 1 from scout_private.checkpoint) or exists(select 1 from scout_private.cooldown) then
   raise exception 'nonempty uninitialized state'; end if;
 if p_legacy is null or jsonb_typeof(p_legacy)<>'array' or p_expected_count is null
    or p_expected_count<0 or p_expected_count>10000 or jsonb_array_length(p_legacy)<>p_expected_count then raise exception 'invalid attempt import count'; end if;
 if p_host_cooldowns is null or jsonb_typeof(p_host_cooldowns)<>'object' or
    (select count(*) from jsonb_object_keys(p_host_cooldowns))>300 then raise exception 'invalid host cooldown import'; end if;
 changed:=scout_private.patch(p_checkpoint);
 for rowv in select value from jsonb_array_elements(p_legacy) loop
   if jsonb_typeof(rowv)<>'object' or (rowv-'t'-'host')<>'{}'::jsonb or jsonb_typeof(rowv->'t') is distinct from 'number' or not rowv ? 'host' then
      raise exception 'invalid legacy attempt'; end if;
   if jsonb_typeof(rowv->'host') not in ('null','string') then raise exception 'invalid legacy host'; end if;
   h:=rowv->>'host';if h is not null and not scout_private.valid_host(h) then raise exception 'invalid legacy host'; end if;
   sec:=(rowv->>'t')::double precision;
   if sec<=0 or sec>scout_private.epoch(t)+60 then raise exception 'invalid legacy time'; end if;
   insert into scout_private.attempt(charged_at,host,legacy) values(to_timestamp(sec),h,true);
 end loop;
 for h,ev in select key,value from jsonb_each(p_host_cooldowns) loop
   if not scout_private.valid_host(h) or jsonb_typeof(ev)<>'number' then raise exception 'invalid legacy cooldown'; end if;
   sec:=(ev::text)::double precision;
   if sec<0 or sec>253402300799 then raise exception 'invalid legacy cooldown time'; end if;
   if sec>scout_private.epoch(t) then insert into scout_private.cooldown(host,until_at) values(h,to_timestamp(sec)); end if;
 end loop;
 update scout_private.control set initialized=true,checkpoint_version=case when changed then 1 else 0 end where singleton;
 select count(*) into n from scout_private.attempt;
 return jsonb_build_object('status','initialized','attempts_imported',n,'enabled',false,'checkpoint_version',case when changed then 1 else 0 end);
end $$;

-- Explicit revocation: default Supabase grants on public routines are not relied on.
revoke all on all functions in schema scout_private from public,anon,authenticated,service_role;
grant execute on all functions in schema scout_private to service_role;
revoke all on function public.scout_status(),public.scout_read(),public.scout_claim(uuid,text),
 public.scout_precharge(uuid,bigint,text,jsonb,bigint),public.scout_save(uuid,bigint,jsonb,bigint),
 public.scout_finish(uuid,bigint,jsonb,bigint,text),public.scout_cooldown(uuid,uuid,bigint,integer),
 public.scout_bootstrap(jsonb,jsonb,jsonb,integer) from public,anon,authenticated,service_role;
grant execute on function public.scout_status(),public.scout_read(),public.scout_claim(uuid,text),
 public.scout_precharge(uuid,bigint,text,jsonb,bigint),public.scout_save(uuid,bigint,jsonb,bigint),
 public.scout_finish(uuid,bigint,jsonb,bigint,text),public.scout_cooldown(uuid,uuid,bigint,integer),
 public.scout_bootstrap(jsonb,jsonb,jsonb,integer) to service_role;
notify pgrst, 'reload schema';

