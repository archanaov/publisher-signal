begin;
do $$
declare r jsonb; legacy jsonb; nowsec double precision:=extract(epoch from clock_timestamp())-7200;
begin
  r:=public.scout_claim(gen_random_uuid(),'run'); if r->>'status'<>'disabled' then raise exception 'TEST disabled claim'; end if;
  select jsonb_agg(jsonb_build_object('t',nowsec+i,'host',case when i<=5 then null when i<=30 then 'alpha.example.org' else 'beta.example.org' end)) into legacy from generate_series(1,60) i;
  r:=public.scout_bootstrap('{"scout_state":{"cards":[],"suppressed_publishers":[]}}',legacy,'{}',60);
  if r->>'status'<>'initialized' or (r->>'attempts_imported')::int<>60 or (r->>'enabled')::bool then raise exception 'TEST bootstrap'; end if;
  r:=public.scout_bootstrap('{"scout_state":{}}','[]','{}',0); if r->>'status'<>'already_initialized' then raise exception 'TEST bootstrap replay'; end if;
  if (select count(*) from scout_private.attempt)<>60 then raise exception 'TEST legacy preservation'; end if;
end $$;
update scout_private.control set enabled=true where singleton and initialized;
set local role service_role;
do $$
declare x jsonb; y jsonb; z jsonb; tok uuid; gen bigint; v bigint; a uuid; h text; i int; owner uuid:=gen_random_uuid(); e jsonb:='{"scout_state":{}}'; 
begin
 if current_user<>'service_role' then raise exception 'TEST role'; end if;
 x:=public.scout_claim(owner,'run');
 if x->>'status'<>'claimed' or (x->>'quota')::int<>60 or jsonb_array_length(x->'budget')<>60 or (x->>'legacy_unknown')::int<>5 then raise exception 'TEST claim/budget %',x->>'status'; end if;
 tok:=(x->>'token')::uuid;gen:=(x->>'generation')::bigint;v:=(x->>'checkpoint_version')::bigint;
 if tok is null or gen<>1 or v<>1 or x#>'{checkpoint,scout_state,cards}'<>'[]'::jsonb then raise exception 'TEST claim checkpoint'; end if;
 y:=public.scout_claim(gen_random_uuid(),'run'); if y->>'status'<>'already_running' then raise exception 'TEST exclusion'; end if;
 y:=public.scout_read(); if y ? 'token' or y->>'status'<>'running' then raise exception 'TEST token redaction'; end if;
 y:=public.scout_precharge(tok,gen,'alpha.example.org',e,v); if y->>'status'<>'host_cap' or (y->>'host_count')::int<>30 then raise exception 'TEST host cap with unknown'; end if;
 y:=public.scout_precharge(tok,gen,'charlie.example.org',e,v+99); if y->>'status'<>'version_conflict' then raise exception 'TEST version conflict'; end if;
 y:=public.scout_precharge(tok,gen,'charlie.example.org','{"scout_state":{"attempts":{"x":{"status":"in-flight"}}}}',v);
 if y->>'status'<>'charged' or (y->>'quota')::int<>61 or (y->>'run_count')::int<>1 or y->>'attempted_at' is null then raise exception 'TEST charge'; end if;
 a:=(y->>'attempt_id')::uuid;v:=(y->>'checkpoint_version')::bigint;
 if v<>2 then raise exception 'TEST version on patch'; end if;
 y:=public.scout_read(); if y#>>'{checkpoint,scout_state,attempts,x,status}'<>'in-flight' then raise exception 'TEST precharge checkpoint'; end if;
 y:=public.scout_precharge(tok,gen,'charlie.example.org',e,v); if y->>'status'<>'pace' then raise exception 'TEST pace'; end if;
 y:=public.scout_cooldown(a,tok,gen,90000); if y->>'status'<>'blocked' or (y->>'retry_seconds')::int<90000 then raise exception 'TEST cooldown'; end if;
 y:=public.scout_precharge(tok,gen,'charlie.example.org',e,v); if y->>'status'<>'cooldown' then raise exception 'TEST cooldown guard'; end if;
 y:=public.scout_precharge(tok,gen,'delta.example.org',e,v); if y->>'status'<>'charged' or (y->>'checkpoint_version')::bigint<>v then raise exception 'TEST empty patch version'; end if;
 begin
   perform public.scout_precharge(tok,gen,'echo.example.org','{"scout_state":{"reviews":{"private":"not allowed"}}}',v);
   raise exception 'TEST unknown key was accepted';
 exception when others then
   if sqlerrm <> 'unknown checkpoint key' then raise; end if;
 end;
 if (select count(*) from scout_private.attempt)<>62 then raise exception 'TEST rejected patch charged'; end if;
 for i in 1..58 loop
   h:='synthetic'||i||'.example.org'; y:=public.scout_precharge(tok,gen,h,e,v);
   if y->>'status'<>'charged' then raise exception 'TEST run charge %/%',i,y->>'status'; end if;
 end loop;
 y:=public.scout_precharge(tok,gen,'extra.example.org',e,v); if y->>'status'<>'run_cap' then raise exception 'TEST run cap'; end if;
 y:=public.scout_finish(tok,gen,'{"scout_state":{"suppressed_publishers":["synthetic publisher"],"completed_leads":{}}}',v,'completed');
 if y->>'status'<>'finished' then raise exception 'TEST finish'; end if;
 y:=public.scout_claim(gen_random_uuid(),'edit');if y->>'status'<>'claimed' or (y->>'generation')::bigint<>2 or y#>'{checkpoint,scout_state,suppressed_publishers}'<>'["synthetic publisher"]'::jsonb then raise exception 'TEST persisted suppression'; end if;
 z:=public.scout_precharge(tok,gen,'extra.example.org',e,v);if z->>'status'<>'stale_lease' then raise exception 'TEST stale token'; end if;
 z:=public.scout_cooldown(a,tok,gen,90001);if z->>'status'<>'blocked' then raise exception 'TEST stale cooldown persistence'; end if;
 z:=public.scout_precharge((y->>'token')::uuid,(y->>'generation')::bigint,'extra.example.org',e,(y->>'checkpoint_version')::bigint);if z->>'status'<>'stale_lease' then raise exception 'TEST edit cannot scan'; end if;
 z:=public.scout_finish((y->>'token')::uuid,(y->>'generation')::bigint,e,(y->>'checkpoint_version')::bigint,'completed');
 if z->>'status'<>'finished' then raise exception 'TEST edit finish'; end if;
 if (select count(*) from scout_private.attempt)<>120 then raise exception 'TEST attempt count'; end if;
 x:=public.scout_claim(gen_random_uuid(),'run');if x->>'status'<>'claimed' then raise exception 'TEST second run claim'; end if;
end $$;
reset role;
-- Simulate crash/expired lease. Earlier ledger entries remain charged.
update scout_private.control set lease_until=clock_timestamp()-interval '1 second' where singleton;
set local role service_role;
do $$
declare x jsonb; y jsonb; old_token uuid; old_gen bigint; old_v bigint;
begin
 select token,generation,checkpoint_version into old_token,old_gen,old_v from scout_private.control where singleton;
 x:=public.scout_claim(gen_random_uuid(),'run');
 if x->>'status'<>'claimed' or (x->>'generation')::bigint<>old_gen+1 then raise exception 'TEST expired fence'; end if;
 y:=public.scout_precharge(old_token,old_gen,'never.example.org','{"scout_state":{}}',old_v);
 if y->>'status'<>'stale_lease' then raise exception 'TEST old fence cannot charge'; end if;
 y:=public.scout_finish((x->>'token')::uuid,(x->>'generation')::bigint,'{"scout_state":{}}',(x->>'checkpoint_version')::bigint,'aborted');
 if y->>'status'<>'finished' then raise exception 'TEST abort'; end if;
end $$;
reset role;
-- Synthetic recent ledger fills the remaining global budget without a network request.
insert into scout_private.attempt(charged_at,host,legacy)
 select statement_timestamp()-interval '1 hour','sim'||i||'.example.org',true from generate_series(1,180) i;
set local role service_role;
do $$
declare x jsonb;
begin
 x:=public.scout_claim(gen_random_uuid(),'run'); if x->>'status'<>'quota_exhausted' or (x->>'quota')::int<>300 then raise exception 'TEST global cap'; end if;
 x:=public.scout_claim(gen_random_uuid(),'edit'); if x->>'status'<>'claimed' then raise exception 'TEST edit while exhausted'; end if;
 if (select count(*) from scout_private.attempt)<>300 then raise exception 'TEST ledger altered'; end if;
end $$;
reset role;
rollback;

