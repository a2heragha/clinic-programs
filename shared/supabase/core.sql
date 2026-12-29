-- ============================================================================================
--  برامج العيادات — قاعدة Supabase المشتركة لكل العيادات
--  كل عيادة في مخطط (schema) خاص بها: c_<code>. لا يوجد استعلام يلمس مخططين في وقت واحد.
--  الوصول الوحيد: الدالة api2(req)
--    - برنامج العيادة: token (رمز المزامنة) → عيادته فقط
--    - صفحة الهاتف: clinic + رقم سري → عيادته فقط
--    - لوحة المدير: admin (رمز المدير)
--  الجداول كلها مقفلة (RLS بلا سياسات، ولا صلاحيات لـ anon). تشغيل الملف مرة ثانية آمن.
-- ============================================================================================

create table if not exists public.clinics (
  code text primary key,                 -- رقم العيادة (غير سري)، مثل zak / anwar / razan
  name text not null,
  kind text not null default 'med',      -- med (طب) | dental (أسنان)
  specialty text not null default 'internal',   -- internal | oncology | dental
  schema_name text not null unique,
  token_hash text,                       -- sha256 لرمز المزامنة (الرمز نفسه لا يُحفظ)
  active boolean not null default true,
  profile jsonb not null default '{}'::jsonb,   -- ترويسة الراشيتة، الأطباء، الميزات…
  devices jsonb not null default '{}'::jsonb,   -- pc → {name, ver, t}
  created timestamptz not null default now(),
  note text);
create table if not exists public.admin_kv (k text primary key, v jsonb);
alter table public.clinics enable row level security;
alter table public.admin_kv enable row level security;
revoke all on public.clinics, public.admin_kv from anon, authenticated;

create or replace function public._sha(s text) returns text language sql immutable as $$
  select encode(sha256(convert_to(coalesce(s, ''), 'UTF8')), 'hex')
$$;
create or replace function public._tok() returns text language sql volatile as $$
  select replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')
$$;

-- ------------------------------------------------------------------ the tables of one medical clinic
create or replace function public._mk_med(sch text) returns void language plpgsql as $$
begin
  execute format('create schema if not exists %I', sch);
  execute format('create table if not exists %I.kv (k text primary key, v jsonb)', sch);
  execute format('create table if not exists %I.appts (uid text primary key, date text, srv_ts bigint not null default 0, updated_at bigint not null default 0, data jsonb not null)', sch);
  execute format('create index if not exists appts_srv on %I.appts(srv_ts)', sch);
  execute format('create index if not exists appts_date on %I.appts(date)', sch);
  execute format('create table if not exists %I.plist (id text primary key, r jsonb not null)', sch);
  execute format('create table if not exists %I.new_patients (uid text primary key, data jsonb not null, pc_id text not null default '''', claim text not null default '''', claim_t bigint not null default 0, created timestamptz not null default now())', sch);
  execute format('create table if not exists %I.phone_files (uid text primary key, data jsonb not null, pc_id text not null default '''', claim text not null default '''', claim_t bigint not null default 0, created timestamptz not null default now())', sch);
  execute format('create table if not exists %I.clinical (id text primary key, js jsonb)', sch);
  execute format('create table if not exists %I.live_parts (seq int not null, i int not null, data text not null, primary key (seq, i))', sch);
  execute format('create table if not exists %I.ops (seq bigint primary key, t bigint, dev text, tbl text, k text, op text, data jsonb)', sch);
  execute format('create table if not exists %I.ops_batches (batch text primary key, t timestamptz not null default now(), ans jsonb)', sch);
  execute format('create table if not exists %I.files (name text primary key, t timestamptz not null default now(), data text not null)', sch);
  execute format('create table if not exists %I.gone (name text primary key, t timestamptz not null default now())', sch);
  execute format('create table if not exists %I.backups (name text primary key, t timestamptz not null default now(), data text not null)', sch);
  execute format('create table if not exists %I.diag (id bigserial primary key, sent timestamptz not null default now(), pc text, ver text, src text, msg text, n text, first text, last text, detail text)', sch);
  execute format('create table if not exists %I.sessions (tok text primary key, name text, role text, exp bigint)', sch);
  execute format('insert into %I.kv values (''lease'', ''{}''), (''idmax'', ''{}''), (''last_ts'', ''0''), (''config'', ''{}''), (''pin_fail'', ''{"n":0,"t":0}'') on conflict do nothing', sch);
  -- locked: only the functions (security definer) reach them
  execute format('revoke all on all tables in schema %I from public, anon, authenticated', sch);
  execute format('revoke all on schema %I from public, anon, authenticated', sch);
end $$;

-- ------------------------------------------------------------------ medical clinic API (runs inside the clinic's schema)
-- called only by api2, after it has set search_path to the clinic's schema — never directly
create or replace function public._next_ts() returns bigint language plpgsql as $$
declare t bigint;
begin
  select greatest((extract(epoch from clock_timestamp()) * 1000)::bigint, (v #>> '{}')::bigint + 1) into t from kv where k = 'last_ts';
  update kv set v = to_jsonb(t) where k = 'last_ts';
  return t;
end $$;

create or replace function public._med_upsert(o jsonb, who text) returns int language plpgsql as $$
declare ex jsonb; exu bigint; d jsonb; c text;
begin
  if coalesce(o->>'uid', '') = '' then return 0; end if;
  select data, updated_at into ex, exu from appts where uid = o->>'uid';
  if found and exu >= coalesce(nullif(o->>'updated_at', '')::numeric, 0)::bigint then return 0; end if;
  d := coalesce(ex, '{}'::jsonb);
  foreach c in array array['uid','date','time','seq','patient_id','name','phone','note','status','updated_at','deleted','age','weight','kind','call','hold','reminded','bp_sys','bp_dia','rbs'] loop
    if o ? c then d := d || jsonb_build_object(c, coalesce(o->>c, '')); end if;
  end loop;
  d := d || jsonb_build_object('srv_ts', public._next_ts()::text, 'by', who);
  insert into appts (uid, date, srv_ts, updated_at, data)
    values (d->>'uid', coalesce(d->>'date', ''), (d->>'srv_ts')::bigint, coalesce(nullif(d->>'updated_at', '')::numeric, 0)::bigint, d)
  on conflict (uid) do update set date = excluded.date, srv_ts = excluded.srv_ts, updated_at = excluded.updated_at, data = excluded.data;
  return 1;
end $$;

-- rows nobody else is handling: each phone registration / photographed result goes to one device only
create or replace function public._med_claim(tbl text, pc text) returns jsonb language plpgsql as $$
declare out jsonb; now_ms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
begin
  execute format('with c as (update %I set claim = $1, claim_t = $2 where pc_id = '''' and (claim = '''' or claim = $1 or $2 - claim_t > 600000) returning data) '
                 'select coalesce(jsonb_agg(data), ''[]'') from c', tbl) into out using pc, now_ms;
  return out;
end $$;

create or replace function public._med_lease() returns jsonb language plpgsql as $$
begin
  return (select '{"holder":"","name":"","beat":0,"pending":"","pending_name":"","pending_t":0,"seq":0,"t":0,"by":"","ops_on":false,"opseq":0}'::jsonb || v from kv where k = 'lease');
end $$;

create or replace function public._med_day(d text) returns jsonb language plpgsql as $$
begin
  return (select coalesce(jsonb_agg(data order by coalesce(nullif(data->>'seq', '')::numeric, 999), data->>'time'), '[]')
  from appts where date = d and coalesce(data->>'deleted', '') <> '1' and coalesce(data->>'hold', '') <> '1');
end $$;

-- the phone page (secretary / doctor): login by the clinic's own PINs, then a session
create or replace function public._med_rpc(fn text, args jsonb, clinic_name text) returns jsonb language plpgsql as $$
declare
  now_ms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  cfg jsonb; u jsonb; s record; pin text; st text; salt text; stok text; fv jsonb; a jsonb; ex jsonb; o jsonb; pid text; nm text;
  ck text; tday text; d7 text; nuid text; mime text; ext text; fname text;
begin
  select coalesce(v, '{}') into cfg from kv where k = 'config';
  if fn = 'apiLogin' then
    pin := coalesce(args->>0, '');
    select v into fv from kv where k = 'pin_fail';
    if (fv->>'n')::int >= 40 and now_ms - (fv->>'t')::bigint < 600000 then
      return '{"ok":false,"error":"محاولات كثيرة — انتظر 10 دقائق / Too many attempts, wait 10 minutes"}';
    end if;
    for u in select * from jsonb_array_elements(coalesce(cfg->'users', '[]')) loop
      st := coalesce(u->>2, ''); salt := split_part(st, '$', 1);
      if position('$' in st) > 1 and salt || '$' || public._sha(salt || pin) = st then
        stok := public._tok();
        delete from sessions where exp < now_ms;
        insert into sessions values (stok, u->>0, u->>1, now_ms + 12 * 3600000);
        update kv set v = '{"n":0,"t":0}' where k = 'pin_fail';
        return jsonb_build_object('ok', true, 'token', stok, 'user', jsonb_build_object('name', u->>0, 'role', u->>1));
      end if;
    end loop;
    if length(pin) >= 4 then
      update kv set v = case when now_ms - (fv->>'t')::bigint > 600000 then jsonb_build_object('n', 1, 't', now_ms)
                             else jsonb_build_object('n', (fv->>'n')::int + 1, 't', now_ms) end where k = 'pin_fail';
    end if;
    return jsonb_build_object('ok', false, 'error', case when jsonb_array_length(coalesce(cfg->'users', '[]')) > 0 then 'WRONG' else 'لم تتم المزامنة مع برنامج العيادة بعد' end);
  end if;
  select * into s from sessions where tok = coalesce(args->>0, '') and exp > now_ms;
  if not found then return '{"ok":false,"error":"LOGIN"}'; end if;
  case fn
  when 'apiBoot' then
    return jsonb_build_object('ok', true, 'user', jsonb_build_object('name', s.name, 'role', s.role),
      'clinic', coalesce(cfg->>'clinic', clinic_name), 'work', coalesce(cfg->'work', '["13:00","21:00"]'), 'wa', coalesce(cfg->>'wa', ''),
      'areas', coalesce(cfg->'areas', '[]'), 'occupations', coalesce(cfg->'occupations', '[]'), 'labs', coalesce(cfg->'labs', '[]'),
      'patients', (select coalesce(jsonb_agg(r), '[]') from plist) ||
                  (select coalesce(jsonb_agg(jsonb_build_array('n:' || uid, data->>'name', data->>'birth_year', data->>'phone', data->>'address', '')), '[]') from new_patients where pc_id = ''),
      'now', now_ms);
  when 'apiDay' then
    return jsonb_build_object('ok', true, 'rows', public._med_day(args->>1));
  when 'apiSaveAppt' then
    if s.role not in ('secretary', 'doctor') then return '{"ok":false,"error":"Not allowed"}'; end if;
    a := coalesce(args->1, '{}');
    ex := null;
    if coalesce(a->>'uid', '') <> '' then select data into ex from appts where uid = a->>'uid'; end if;
    if ex is null and coalesce(a->>'date', '') <> '' and coalesce(a->>'hold', '') <> '1' then
      pid := trim(coalesce(a->>'patient_id', '')); nm := trim(coalesce(a->>'name', ''));
      select data into ex from appts where date = a->>'date' and coalesce(data->>'deleted', '') <> '1' and coalesce(data->>'hold', '') <> '1'
        and case when pid <> '' then trim(coalesce(data->>'patient_id', '')) = pid
                 else nm <> '' and trim(coalesce(data->>'patient_id', '')) = '' and trim(coalesce(data->>'name', '')) = nm end limit 1;
      if ex is not null and a->>'status' = '' then a := a - 'status'; end if;
    end if;
    if s.role = 'doctor' and ex is null then return '{"ok":false,"error":"Read only"}'; end if;
    o := coalesce(ex, jsonb_build_object('uid', replace(gen_random_uuid()::text, '-', ''), 'deleted', '0', 'status', ''));
    if coalesce(a->>'weight', '') <> '' and not (a->>'weight' ~ '^[0-9.]+$' and (a->>'weight')::numeric between 2 and 300) then
      return '{"ok":false,"error":"الوزن بين 2 و 300 كغم"}';
    end if;
    if s.role = 'doctor' then
      if a ? 'status' then o := o || jsonb_build_object('status', a->>'status'); end if;
    else
      foreach ck in array array['date','time','patient_id','name','phone','note','status','deleted','age','weight','kind','call','hold','reminded'] loop
        if a ? ck then o := o || jsonb_build_object(ck, coalesce(a->>ck, '')); end if;
      end loop;
    end if;
    if coalesce(o->>'hold', '') <> '1' then o := o || '{"hold":"0"}'; end if;
    if coalesce(o->>'date', '') = '' then return '{"ok":false,"error":"No date"}'; end if;
    if ex is null then
      o := o || jsonb_build_object('seq', (select coalesce(max(nullif(data->>'seq', '')::numeric), 0) + 1 from appts where date = o->>'date')::bigint::text);
    end if;
    o := o || jsonb_build_object('updated_at', now_ms::text);
    perform public._med_upsert(o, 'phone:' || s.name);
    return jsonb_build_object('ok', true, 'uid', o->>'uid');
  when 'apiNewPatient' then
    if s.role not in ('secretary', 'doctor') then return '{"ok":false,"error":"Not allowed"}'; end if;
    a := coalesce(args->1, '{}');
    if trim(coalesce(a->>'name', '')) = '' then return '{"ok":false,"error":"اكتب الاسم"}'; end if;
    nuid := replace(gen_random_uuid()::text, '-', '');
    insert into new_patients (uid, data) values (nuid, jsonb_build_object('uid', nuid, 'name', trim(a->>'name'), 'gender', coalesce(a->>'gender', ''),
      'birth_year', coalesce(a->>'birth_year', ''), 'phone', coalesce(a->>'phone', ''), 'address', coalesce(a->>'address', ''),
      'occupation', coalesce(a->>'occupation', ''), 'by', 'phone:' || s.name, 'created', to_char(now() at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), 'pc_id', ''));
    return jsonb_build_object('ok', true, 'id', 'n:' || nuid);
  when 'apiClinical' then
    if s.role <> 'doctor' then return '{"ok":false,"error":"Doctor only"}'; end if;
    return jsonb_build_object('ok', true, 'c', (select js from clinical where id = args->>1));
  when 'apiRecall' then
    tday := to_char(now() at time zone 'Asia/Baghdad', 'YYYY-MM-DD');
    d7 := to_char((now() at time zone 'Asia/Baghdad') + interval '7 days', 'YYYY-MM-DD');
    return jsonb_build_object('ok', true,
      'hold', (select coalesce(jsonb_agg(data order by date), '[]') from appts where coalesce(data->>'deleted', '') <> '1' and data->>'hold' = '1'),
      'calls', (select coalesce(jsonb_agg(data order by date), '[]') from appts where coalesce(data->>'deleted', '') <> '1' and data->>'kind' = 'auto'
                and coalesce(data->>'hold', '') <> '1' and coalesce(data->>'call', '') in ('', 'noans') and coalesce(data->>'status', '') = '' and date between tday and d7));
  when 'apiUploadFile' then
    if s.role not in ('secretary', 'doctor') then return '{"ok":false,"error":"Not allowed"}'; end if;
    a := coalesce(args->1, '{}');
    pid := trim(coalesce(a->>'patient_id', ''));
    if pid = '' then return '{"ok":false,"error":"No patient"}'; end if;
    mime := coalesce(nullif(a->>'mime', ''), 'image/jpeg');
    if not (mime like 'image/%' or mime = 'application/pdf') then return '{"ok":false,"error":"صورة أو PDF فقط"}'; end if;
    if coalesce(a->>'data', '') = '' then return '{"ok":false,"error":"الملف فارغ"}'; end if;
    if length(a->>'data') > 20000000 then return '{"ok":false,"error":"الملف أكبر من 15 MB"}'; end if;
    nuid := left(replace(gen_random_uuid()::text, '-', ''), 16);
    ext := case mime when 'application/pdf' then 'pdf' when 'image/png' then 'png' else 'jpg' end;
    fname := regexp_replace(pid, '[^0-9a-zA-Z]', '_', 'g') || '__phone_' || nuid || '.' || ext;
    insert into files (name, data) values (fname, a->>'data') on conflict do nothing;
    insert into phone_files (uid, data) values (nuid, jsonb_build_object('uid', nuid, 'patient_id', pid, 'name', left(coalesce(a->>'name', ''), 120),
      'mime', mime, 'fname', fname, 'date', left(coalesce(a->>'date', ''), 10), 'by', 'phone:' || s.name, 'created', now_ms::text, 'pc_id', ''));
    return jsonb_build_object('ok', true, 'uid', nuid);
  else
    return '{"ok":false,"error":"Unknown"}';
  end case;
end $$;

create or replace function public._med_api(req jsonb, clinic_name text) returns jsonb language plpgsql as $$
declare
  a text := coalesce(req->>'action', '');
  now_ms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  L jsonb; r jsonb; n int := 0; since bigint; cur bigint; s int; part int; parts int; sz int; alld text; total int;
  mx jsonb; mx0 jsonb; nx jsonb; k0 text; mp jsonb; remap jsonb; idt text[] := array['patients','visits','visit_meds','labs','files','links','rx_templates','users'];
  fkm jsonb := '{"visits":{"patient_id":"patients"},"visit_meds":{"visit_id":"visits"},"labs":{"patient_id":"patients","visit_id":"visits"},"files":{"patient_id":"patients","visit_id":"visits"},"links":{"a_id":"patients","b_id":"patients"}}';
  o jsonb; d jsonb; tb text; kk text; nid bigint; e record; pt text; sq bigint; frst bigint; me text; old text; js text; vv jsonb;
begin
  if a = 'rpc' then return public._med_rpc(coalesce(req->>'fn', ''), coalesce(req->'args', '[]'), clinic_name); end if;
  L := public._med_lease();
  if coalesce(req->>'v', '') = '' and a <> 'ping' and (L->>'ops_on')::boolean then
    return '{"ok":false,"old":true,"error":"This program is too old for this clinic — close it and open it again (it updates itself), or install the new version"}';
  end if;
  case a
  when 'ping' then return jsonb_build_object('ok', true, 'clinic', clinic_name);
  when 'push' then
    for o in select * from jsonb_array_elements(coalesce(req->'rows', '[]')) loop
      n := n + public._med_upsert(o, case when coalesce((req->>'multi')::boolean, false) then 'pc:' || coalesce(req->>'pc', '') else 'clinic' end);
    end loop;
    return jsonb_build_object('ok', true, 'accepted', n);
  when 'pull' then                       -- the last 2 minutes again: phone writes may land just behind the cursor
    since := coalesce(nullif(req->>'since', '')::numeric, 0)::bigint;
    me := 'pc:' || coalesce(req->>'pc', ''); old := case when coalesce((req->>'multi')::boolean, false) then '' else 'clinic' end;
    select coalesce(max(srv_ts), since) into cur from appts;
    return jsonb_build_object('ok', true, 'cursor', greatest(cur, since),
      'rows', (select coalesce(jsonb_agg(data order by srv_ts), '[]') from appts where srv_ts > since - 120000 and coalesce(data->>'by', '') not in (me, old)),
      'new_patients', case when coalesce((req->>'multi')::boolean, false) then public._med_claim('new_patients', coalesce(req->>'pc', ''))
                           else (select coalesce(jsonb_agg(data), '[]') from new_patients where pc_id = '') end,
      'new_files', case when coalesce((req->>'multi')::boolean, false) then public._med_claim('phone_files', coalesce(req->>'pc', '')) else '[]'::jsonb end);
  when 'ack_patients' then
    for r in select * from jsonb_array_elements(coalesce(req->'rows', '[]')) loop
      update new_patients set pc_id = r->>1, data = data || jsonb_build_object('pc_id', r->>1) where uid = r->>0 and pc_id = '';
    end loop;
    return '{"ok":true}';
  when 'ack_files' then
    for r in select * from jsonb_array_elements(coalesce(req->'rows', '[]')) loop
      update phone_files set pc_id = r->>1, data = data || jsonb_build_object('pc_id', r->>1) where uid = r->>0 and pc_id = '';
    end loop;
    return '{"ok":true}';
  when 'patients' then
    delete from plist where true;
    insert into plist (id, r) select x->>0, jsonb_build_array(coalesce(x->>0, ''), coalesce(x->>1, ''), coalesce(x->>2, ''), coalesce(x->>3, ''), coalesce(x->>4, ''), coalesce(x->>5, ''))
      from jsonb_array_elements(coalesce(req->'rows', '[]')) x on conflict (id) do nothing;
    get diagnostics n = row_count;
    return jsonb_build_object('ok', true, 'count', n);
  when 'clinical' then
    for r in select * from jsonb_array_elements(coalesce(req->'rows', '[]')) loop
      vv := case when jsonb_typeof(r->1) = 'string' then (r->>1)::jsonb else r->1 end;
      insert into clinical values (r->>0, vv) on conflict (id) do update set js = excluded.js;
    end loop;
    delete from clinical where id in (select jsonb_array_elements_text(coalesce(req->'remove', '[]')));
    return jsonb_build_object('ok', true, 'count', jsonb_array_length(coalesce(req->'rows', '[]')));
  when 'config' then
    update kv set v = coalesce(req->'config', '{}') where k = 'config';
    return '{"ok":true}';
  -- ---------------------------------------------------------- hand-over / several devices
  when 'lease' then return L || '{"ok":true}';
  when 'claim' then
    if coalesce((req->>'force')::boolean, false) or L->>'holder' = '' or L->>'holder' = req->>'pc' or now_ms - (L->>'beat')::bigint > 90000 then
      L := L || jsonb_build_object('holder', req->>'pc', 'name', coalesce(req->>'name', ''), 'beat', now_ms, 'pending', '', 'pending_name', '', 'pending_t', 0);
    else
      L := L || jsonb_build_object('pending', req->>'pc', 'pending_name', coalesce(req->>'name', ''), 'pending_t', now_ms);
    end if;
    update kv set v = L where k = 'lease';
    return L || '{"ok":true}';
  when 'beat' then
    if L->>'holder' = req->>'pc' then L := L || jsonb_build_object('beat', now_ms); end if;
    if L->>'pending' <> '' and now_ms - (L->>'pending_t')::bigint > 180000 then L := L || '{"pending":"","pending_name":"","pending_t":0}'; end if;
    update kv set v = L where k = 'lease';
    return L || '{"ok":true}';
  when 'release' then
    if L->>'holder' = req->>'pc' then
      L := L || jsonb_build_object('holder', L->>'pending', 'name', L->>'pending_name', 'beat', now_ms, 'pending', '', 'pending_name', '', 'pending_t', 0);
      update kv set v = L where k = 'lease';
    end if;
    return L || '{"ok":true}';
  when 'db_push' then                    -- whole (data) or in parts (part / parts); the last part publishes it
    if (L->>'ops_on')::boolean then
      if coalesce(req->>'opseq', '') = '' then return '{"ok":false,"error":"This program is too old for this clinic — restart it to update"}'; end if;
      if (req->>'opseq')::bigint < (L->>'opseq')::bigint then return jsonb_build_object('ok', true, 'seq', L->'seq', 't', L->'t', 'skipped', true); end if;
    elsif L->>'holder' <> req->>'pc' then
      return jsonb_build_object('ok', false, 'error', 'not holder', 'holder', L->>'holder', 'name', L->>'name');
    end if;
    s := (L->>'seq')::int + 1;
    part := coalesce((req->>'part')::int, 0); parts := coalesce((req->>'parts')::int, 1);
    if part = 0 then delete from live_parts where seq = s; end if;
    insert into live_parts values (s, part, req->>'data') on conflict (seq, i) do update set data = excluded.data;
    if part < parts - 1 then return jsonb_build_object('ok', true, 'part', part); end if;
    if (select count(*) from live_parts where seq = s) <> parts then return '{"ok":false,"error":"missing parts"}'; end if;
    L := L || jsonb_build_object('seq', s, 't', now_ms, 'beat', now_ms, 'by', coalesce(nullif(req->>'name', ''), L->>'name'), 'file', 'sb:' || s);
    if (L->>'ops_on')::boolean then L := L || jsonb_build_object('opseq', (req->>'opseq')::bigint); end if;
    update kv set v = L where k = 'lease';
    delete from live_parts where seq < s - 2;
    return jsonb_build_object('ok', true, 'seq', s, 't', now_ms);
  when 'db_pull' then                    -- the newest copy; in parts of ≤400 KB when asked (phones on mobile data)
    s := (L->>'seq')::int;
    if s = 0 or not exists (select 1 from live_parts where seq = s) then return '{"ok":true,"seq":0}'; end if;
    select string_agg(data, '' order by i) into alld from live_parts where seq = s;
    if req ? 'part' and jsonb_typeof(req->'part') <> 'null' then
      sz := greatest(50000, least(coalesce(nullif(req->>'size', '')::int, 400000), 400000));
      total := greatest(1, ceil(length(alld)::numeric / sz)::int);
      part := least(coalesce((req->>'part')::int, 0), total - 1);
      return jsonb_build_object('ok', true, 'seq', s, 't', L->'t', 'by', coalesce(L->>'by', ''), 'opseq', L->'opseq', 'ops_on', L->'ops_on',
        'file', 'sb:' || s, 'part', part, 'parts', total, 'data', substr(alld, part * sz + 1, sz));
    end if;
    return jsonb_build_object('ok', true, 'seq', s, 't', L->'t', 'by', coalesce(L->>'by', ''), 'opseq', L->'opseq', 'ops_on', L->'ops_on', 'data', alld);
  when 'ops_init' then
    if (L->>'ops_on')::boolean then return L || '{"ok":true,"already":true}'; end if;
    mx := '{}';
    for e in select key, value from jsonb_each(coalesce(req->'floor', '{}')) loop
      mx := mx || jsonb_build_object(e.key, coalesce(nullif(e.value #>> '{}', '')::numeric, 0)::bigint);
    end loop;
    update kv set v = mx where k = 'idmax';
    L := L || '{"ops_on":true,"opseq":0,"holder":"","name":"","pending":"","pending_name":"","pending_t":0}';
    update kv set v = L where k = 'lease';
    return L || '{"ok":true}';
  when 'ops_push' then
    select ans into r from ops_batches where batch = req->>'batch';
    if found then return r; end if;
    select v into mx from kv where k = 'idmax';
    for e in select key, value from jsonb_each(coalesce(req->'floor', '{}')) loop
      mx := mx || jsonb_build_object(e.key, greatest(coalesce((mx->>e.key)::bigint, 0), coalesce(nullif(e.value #>> '{}', '')::numeric, 0)::bigint));
    end loop;
    -- A number is given once, for ever, and the numbers given here lie above every number of this list: so none of them is at the
    -- same time the old number of another row that waits in it (a device that changed its rows one after the other mixed them up)
    mx0 := mx; nx := mx;
    for e in select x->>'tbl' as key, max((x->>'k')::bigint) as value from jsonb_array_elements(coalesce(req->'ops', '[]')) x
             where x->>'op' = 'i' and x->>'tbl' = any(idt) group by 1 loop
      nx := nx || jsonb_build_object(e.key, greatest(coalesce((nx->>e.key)::bigint, 0), e.value));
    end loop;
    mp := '{}'; remap := '[]';
    select coalesce(max(seq), 0) into sq from ops;
    frst := sq + 1;
    for o in select * from jsonb_array_elements(coalesce(req->'ops', '[]')) loop
      tb := o->>'tbl'; kk := o->>'k'; d := o->'data';
      if tb = any(idt) then
        k0 := kk;
        if mp ? tb and (mp->tb) ? kk then kk := mp->tb->>kk; end if;
        if o->>'op' = 'i' then
          if k0::bigint <= coalesce((mx0->>tb)::bigint, 0) or (mp ? tb and (mp->tb) ? k0) then
            nid := greatest(coalesce((nx->>tb)::bigint, 0), coalesce((mx->>tb)::bigint, 0)) + 1;
            nx := nx || jsonb_build_object(tb, nid);
            remap := remap || jsonb_build_array(jsonb_build_object('tbl', tb, 'old', k0::bigint, 'new', nid));
            kk := nid::text;
          end if;
          mp := mp || jsonb_build_object(tb, coalesce(mp->tb, '{}') || jsonb_build_object(k0, kk));
          mx := mx || jsonb_build_object(tb, greatest(coalesce((mx->>tb)::bigint, 0), kk::bigint));
        end if;
        if d is not null and jsonb_typeof(d) = 'object' then
          if d ? 'id' then d := d || jsonb_build_object('id', kk::bigint); end if;
          for e in select key, value from jsonb_each(coalesce(fkm->tb, '{}')) loop
            pt := e.value #>> '{}';
            if d ? e.key and jsonb_typeof(d->e.key) <> 'null' and mp ? pt and (mp->pt) ? (d->>e.key) then
              d := d || jsonb_build_object(e.key, (mp->pt->>(d->>e.key))::bigint);
            end if;
          end loop;
        end if;
      end if;
      sq := sq + 1;
      insert into ops values (sq, now_ms, coalesce(req->>'device', ''), tb, kk, o->>'op', d);
    end loop;
    -- a number used twice in the list (a line written, removed and written again) stands for its last use
    select coalesce(jsonb_agg(z.x order by z.n), '[]') into remap
      from (select distinct on (y.x->>'tbl', y.x->>'old') y.x, y.n from jsonb_array_elements(remap) with ordinality y(x, n)
            order by y.x->>'tbl', y.x->>'old', y.n desc) z;
    update kv set v = mx where k = 'idmax';
    r := jsonb_build_object('ok', true, 'from', frst, 'last', sq, 'remap', remap);
    if coalesce(req->>'batch', '') <> '' then
      insert into ops_batches (batch, ans) values (req->>'batch', r) on conflict do nothing;
      delete from ops_batches where t < now() - interval '2 days';
    end if;
    return r;
  when 'ops_pull' then
    since := greatest(coalesce(nullif(req->>'since', '')::numeric, 0)::bigint, 0);
    select coalesce(jsonb_agg(jsonb_build_object('seq', x.seq, 'dev', x.dev, 'tbl', x.tbl, 'k', x.k, 'op', x.op, 'data', x.data) order by x.seq), '[]'),
           coalesce(max(x.seq), since) into r, cur
      from (select * from ops where seq > since order by seq limit 1000) x;
    select coalesce(max(seq), 0) into sq from ops;
    return jsonb_build_object('ok', true, 'ops', r, 'last', cur, 'more', sq > cur, 'top', sq,
      'appts', (select coalesce(max(srv_ts), 0) from appts));      -- when an appointment was last changed: fetched only when there is something new
  -- ---------------------------------------------------------- attached files (kept here until they are taken off, then only on the PCs)
  when 'files_list' then
    -- attached files stay here one week, then only on the devices that have them (they are never uploaded again)
    insert into gone (name) select name from files where t < now() - interval '7 days' on conflict do nothing;
    delete from files where t < now() - interval '7 days';
    return jsonb_build_object('ok', true, 'names', (select coalesce(jsonb_agg(name), '[]') from files),
                              'gone', (select coalesce(jsonb_agg(name), '[]') from gone));
  when 'file_put' then
    if exists (select 1 from gone where name = req->>'fname') then return '{"ok":true,"gone":true}'; end if;
    insert into files (name, data) values (req->>'fname', req->>'data') on conflict do nothing;
    return '{"ok":true}';
  when 'file_get' then
    select data into js from files where name = req->>'fname';
    if js is null then return '{"ok":false,"error":"missing file"}'; end if;
    return jsonb_build_object('ok', true, 'data', js);
  when 'file_del' then
    for js in select jsonb_array_elements_text(case when req ? 'fnames' then req->'fnames' else jsonb_build_array(req->>'fname') end) loop
      delete from files where name = js;
      insert into gone (name) values (js) on conflict do nothing;
    end loop;
    return jsonb_build_object('ok', true, 'gone', (select count(*) from gone));
  when 'backup' then
    insert into backups (name, data) values (coalesce(req->>'name', 'clinic.db'), req->>'data') on conflict (name) do update set data = excluded.data, t = now();
    delete from backups where name not in (select name from backups order by t desc limit 7);
    return jsonb_build_object('ok', true, 'name', req->>'name');
  when 'diag' then
    insert into diag (pc, ver, src, msg, n, first, last, detail)
      select coalesce(req->>'pc', ''), coalesce(req->>'ver', ''), left(x->>'src', 2000), left(x->>'msg', 2000), left(x->>'n', 50), left(x->>'first', 50), left(x->>'last', 50), left(x->>'detail', 2000)
      from (select * from jsonb_array_elements(coalesce(req->'rows', '[]')) limit 300) t(x);
    get diagnostics n = row_count;
    delete from diag where id < (select coalesce(max(id), 0) - 5000 from diag);
    return jsonb_build_object('ok', true, 'n', n);
  else
    return '{"ok":false,"error":"Unknown action"}';
  end case;
end $$;


-- ------------------------------------------------------------------ the tables of one dental clinic (the same as Azher's clinic in public)
create or replace function public._mk_dental(sch text, tok text) returns void language plpgsql as $$
begin
  execute format('create schema if not exists %I', sch);
  execute format('create table if not exists %I.appts (uid text primary key, date text, time text, name text, age text, phone text, area text, work text, note text, '
                 'status text, patient_id text, updated_at bigint not null default 0, deleted text not null default ''0'', srv_ts bigint not null default 0, by text, doctor text)', sch);
  execute format('create index if not exists appts_srv on %I.appts(srv_ts)', sch);
  execute format('create index if not exists appts_date on %I.appts(date)', sch);
  execute format('create table if not exists %I.patients (id text primary key, name text, age text, phone text, area text, nm text)', sch);
  execute format('create table if not exists %I.kv (k text primary key, v jsonb)', sch);
  execute format('create table if not exists %I.live_parts (seq int not null, i int not null, data text not null, primary key (seq, i))', sch);
  execute format('create table if not exists %I.backups (name text primary key, t timestamptz not null default now(), data text not null)', sch);
  execute format('create table if not exists %I.ops (seq bigint primary key, t bigint, dev text, tbl text, k text, op text, data jsonb)', sch);
  execute format('create table if not exists %I.ops_batches (batch text primary key, t timestamptz not null default now(), ans jsonb)', sch);
  execute format('insert into %I.kv values (''token'', to_jsonb($1::text)), (''lease'', ''{}''), (''config'', ''{}''), (''last_ts'', ''0''), (''idmax'', ''{}''), (''pin_fail'', ''{"n":0,"t":0}'') on conflict do nothing', sch) using tok;
  execute format('revoke all on all tables in schema %I from public, anon, authenticated', sch);
  execute format('revoke all on schema %I from public, anon, authenticated', sch);
end $$;

-- the appointments of the dental clinics (the secretary's screen on the phone); in the schema chosen by api2, like the function below
set check_function_bodies = off;      -- (their tables are in the clinic's own schema)
create or replace function public._norm(s text) returns text language sql immutable as $$
  select regexp_replace(translate(trim(coalesce(s, '')), 'أإآٱةى', 'ااااهي'), '\s+', ' ', 'g')
$$;

create or replace function public._upsert(o jsonb, who text) returns int language plpgsql as $$
declare ex bigint;
begin
  if coalesce(o->>'uid', '') = '' then return 0; end if;
  select updated_at into ex from appts where uid = o->>'uid';
  if found and ex >= coalesce(nullif(o->>'updated_at', '')::bigint, 0) then return 0; end if;
  insert into appts as a (uid, date, time, name, age, phone, area, work, note, status, patient_id, updated_at, deleted, srv_ts, by, doctor)
  values (o->>'uid', coalesce(o->>'date', ''), coalesce(o->>'time', ''), coalesce(o->>'name', ''), coalesce(o->>'age', ''),
          coalesce(o->>'phone', ''), coalesce(o->>'area', ''), coalesce(o->>'work', ''), coalesce(o->>'note', ''),
          coalesce(o->>'status', ''), coalesce(o->>'patient_id', ''), coalesce(nullif(o->>'updated_at', '')::bigint, 0),
          case when o->>'deleted' in ('1', 'true') then '1' else '0' end, _next_ts(), who, coalesce(o->>'doctor', ''))
  on conflict (uid) do update set date = excluded.date, time = excluded.time, name = excluded.name, age = excluded.age,
    phone = excluded.phone, area = excluded.area, work = excluded.work, note = excluded.note, status = excluded.status,
    patient_id = excluded.patient_id, updated_at = excluded.updated_at, deleted = excluded.deleted,
    srv_ts = excluded.srv_ts, by = excluded.by, doctor = excluded.doctor;
  return 1;
end $$;

-- the day's appointments: by doctor (in the program's order, no doctor last), then by time
create or replace function public._list(d text) returns jsonb language sql as $$
  with o as (select jsonb_array_elements(coalesce((select v->'doctors' from kv where k = 'config'), '[]'::jsonb)) ->> 0 as code),
       ord as (select code, row_number() over () as n from o)
  select coalesce(jsonb_agg(to_jsonb(a) - 'srv_ts' order by
           case when coalesce(a.doctor, '') = '' then 999 else coalesce((select n from ord where ord.code = a.doctor), 900) end,
           a.doctor, coalesce(nullif(a.time, ''), '99:99')), '[]'::jsonb)
  from appts a where a.date = d and a.deleted <> '1'
$$;

set check_function_bodies = on;

-- the dental program's functions, for any dental clinic (its schema is chosen by api2 before the call)
create or replace function public._dental_api(req jsonb) returns jsonb language plpgsql as $$
declare
  a text := coalesce(req->>'action', '');
  now_ms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  L jsonb; cfg jsonb; n int := 0; r jsonb; cur bigint; since bigint; parts int; part int; s int; w text[]; q text;
  role text := ''; pv jsonb; fv jsonb; h text;
  mx jsonb; mx0 jsonb; nx jsonb; k0 text; mp jsonb; remap jsonb; idt text[]; fkm jsonb; o jsonb; d jsonb; tb text; kk text; nid bigint; e record; pt text; sq bigint; frst bigint;
begin
  perform pg_advisory_xact_lock(hashtext(current_schema()));        -- one request at a time per clinic
  if coalesce(req->>'token', '') <> '' and req->>'token' = (select v #>> '{}' from kv where k = 'token') then
    role := 'program';
  elsif coalesce(req->>'pin', '') <> '' then  -- the phone app: the PIN decides doctor or secretary
    select v into pv from kv where k = 'pins';
    select v into fv from kv where k = 'pin_fail';
    if (fv->>'n')::int >= 8 and now_ms - (fv->>'t')::bigint < 900000 then
      return jsonb_build_object('ok', false, 'error', 'محاولات خاطئة كثيرة — انتظر ربع ساعة ثم حاول', 'pin', true);
    end if;
    if pv is not null then
      h := encode(sha256(convert_to((pv->>'salt') || (req->>'pin'), 'UTF8')), 'hex');
      role := case h when pv->>'doctor' then 'doctor' when pv->>'secretary' then 'secretary' else '' end;
    end if;
    if role = '' then
      fv := case when now_ms - (fv->>'t')::bigint > 900000 then jsonb_build_object('n', 1, 't', now_ms)
                else jsonb_build_object('n', (fv->>'n')::int + 1, 't', now_ms) end;
      update kv set v = fv where k = 'pin_fail';
      return jsonb_build_object('ok', false, 'error', 'الرقم السري غير صحيح', 'pin', true);
    end if;
    if a not in ('who', 'init', 'list', 'prayers', 'search', 'save', 'delete') then
      return jsonb_build_object('ok', false, 'error', 'غير مسموح');
    end if;
    req := req || jsonb_build_object('me', case role when 'doctor' then 'الطبيب' else 'السكرتير' end);
  else
    return jsonb_build_object('ok', false, 'error', 'رمز المزامنة غير صحيح');
  end if;
  -- several devices: a program from before that would work alone on its own copy — refused until it updates itself
  if role = 'program' and coalesce(req->>'v', '') = '' and a <> 'ping'
     and coalesce(((select v from kv where k = 'lease')->>'ops_on')::boolean, false) then
    return jsonb_build_object('ok', false, 'old', true, 'error', 'البرنامج قديم — أغلقه وافتحه من جديد ليتحدث');
  end if;
  select '{"holder":"","name":"","beat":0,"pending":"","pending_name":"","pending_t":0,"seq":0,"t":0,"by":"","ops_on":false,"opseq":0}'::jsonb || v into L from kv where k = 'lease';
  select coalesce(v, '{}'::jsonb) into cfg from kv where k = 'config';

  case a
  when 'ping' then return jsonb_build_object('ok', true, 'clinic', coalesce(req->>'_clinic_name', 'عيادة أزهر وعلي'), 'now', now_ms);
  when 'who' then              -- the phone app after the PIN: the doctor's phone also gets the sync code for the full program
    update kv set v = '{"n":0,"t":0}' where k = 'pin_fail';
    return jsonb_build_object('ok', true, 'role', role,
      'token', case when role = 'doctor' then (select v #>> '{}' from kv where k = 'token') end);
  when 'set_pins' then         -- from the clinic program (sync code): new PIN hashes
    if role <> 'program' then return '{"ok":false,"error":"غير مسموح"}'; end if;
    insert into kv values ('pins', req->'pins') on conflict (k) do update set v = excluded.v;
    return '{"ok":true}';

  -- ---------------------------------------------------------- hand-over: one device at a time
  when 'lease' then return L || '{"ok":true}';
  when 'claim' then
    if coalesce((req->>'force')::boolean, false) or L->>'holder' = '' or L->>'holder' = req->>'pc' or now_ms - (L->>'beat')::bigint > 90000 then
      L := L || jsonb_build_object('holder', req->>'pc', 'name', coalesce(req->>'name', ''), 'beat', now_ms, 'pending', '', 'pending_name', '', 'pending_t', 0);
    else
      L := L || jsonb_build_object('pending', req->>'pc', 'pending_name', coalesce(req->>'name', ''), 'pending_t', now_ms);
    end if;
    update kv set v = L where k = 'lease';
    return L || '{"ok":true}';
  when 'beat' then
    if L->>'holder' = req->>'pc' then L := L || jsonb_build_object('beat', now_ms); end if;
    if L->>'pending' <> '' and now_ms - (L->>'pending_t')::bigint > 180000 then
      L := L || '{"pending":"","pending_name":"","pending_t":0}';
    end if;
    update kv set v = L where k = 'lease';
    return L || '{"ok":true}';
  when 'release' then
    if L->>'holder' = req->>'pc' then
      L := L || jsonb_build_object('holder', L->>'pending', 'name', L->>'pending_name', 'beat', now_ms, 'pending', '', 'pending_name', '', 'pending_t', 0);
      update kv set v = L where k = 'lease';
    end if;
    return L || '{"ok":true}';
  when 'db_push' then           -- the database (gzip, base64), in parts: part 0..parts-1; the last part publishes it
    if (L->>'ops_on')::boolean then      -- several devices: a full copy (for new devices), with its place in the change list
      if coalesce(req->>'opseq', '') = '' then return '{"ok":false,"error":"البرنامج قديم — أعد تشغيله ليتحدث"}'; end if;
      if (req->>'opseq')::bigint < (L->>'opseq')::bigint then
        return jsonb_build_object('ok', true, 'seq', L->'seq', 't', L->'t', 'skipped', true);
      end if;
    elsif L->>'holder' <> req->>'pc' then
      return jsonb_build_object('ok', false, 'error', 'not holder', 'holder', L->>'holder', 'name', L->>'name');
    end if;
    s := (L->>'seq')::int + 1;
    part := coalesce((req->>'part')::int, 0);
    parts := coalesce((req->>'parts')::int, 1);
    if part = 0 then delete from live_parts where seq = s; end if;
    insert into live_parts values (s, part, req->>'data') on conflict (seq, i) do update set data = excluded.data;
    if part < parts - 1 then return jsonb_build_object('ok', true, 'part', part); end if;
    if (select count(*) from live_parts where seq = s) <> parts then
      return jsonb_build_object('ok', false, 'error', 'missing parts');
    end if;
    L := L || jsonb_build_object('seq', s, 't', now_ms, 'beat', now_ms, 'by', case when (L->>'ops_on')::boolean then coalesce(req->>'name', '') else L->>'name' end);
    if (L->>'ops_on')::boolean then L := L || jsonb_build_object('opseq', (req->>'opseq')::bigint); end if;
    update kv set v = L where k = 'lease';
    delete from live_parts where seq < s - 2;
    return jsonb_build_object('ok', true, 'seq', s, 't', now_ms);
  when 'db_pull' then
    s := coalesce(nullif(req->>'seq', '')::int, (L->>'seq')::int);
    if s = 0 then return '{"ok":true,"seq":0}'; end if;
    part := coalesce((req->>'part')::int, 0);
    select count(*) into parts from live_parts where seq = s;
    if parts = 0 then return jsonb_build_object('ok', false, 'error', 'copy not found'); end if;
    return jsonb_build_object('ok', true, 'seq', s, 't', case when s = (L->>'seq')::int then L->'t' else to_jsonb(0) end,
      'by', coalesce(L->>'by', ''), 'part', part, 'parts', parts, 'data', (select data from live_parts where seq = s and i = part),
      'ops_on', L->'ops_on', 'opseq', L->'opseq');

  -- ---------------------------------------------------------- several devices at the same time (opsync.py)
  when 'ops_init' then          -- the first device on the new way: the numbers already used; the change list starts
    if (L->>'ops_on')::boolean then return L || '{"ok":true,"already":true}'; end if;
    update kv set v = coalesce(req->'floor', '{}'::jsonb) where k = 'idmax';
    L := L || '{"ops_on":true,"opseq":0,"holder":"","name":"","pending":"","pending_name":"","pending_t":0}';
    update kv set v = L where k = 'lease';
    return L || '{"ok":true}';
  when 'ops_push' then
    select ans into r from ops_batches where batch = req->>'batch';
    if found then return r; end if;             -- the same batch again (the answer was lost): the same answer
    select v into mx from kv where k = 'idmax';
    for e in select key, value from jsonb_each(coalesce(req->'floor', '{}'::jsonb)) loop
      mx := mx || jsonb_build_object(e.key, greatest(coalesce((mx->>e.key)::bigint, 0), (e.value #>> '{}')::bigint));
    end loop;
    idt := array(select jsonb_array_elements_text(coalesce(req->'idt', '[]'::jsonb)));
    fkm := coalesce(req->'fk', '{}'::jsonb);
    -- A number is given once, for ever, and the numbers given here lie above every number of this list: so none of them is at the
    -- same time the old number of another row that waits in it (a device that changed its rows one after the other mixed them up)
    mx0 := mx; nx := mx;
    for e in select x->>'tbl' as key, max((x->>'k')::bigint) as value from jsonb_array_elements(coalesce(req->'ops', '[]'::jsonb)) x
             where x->>'op' = 'i' and x->>'tbl' = any(idt) group by 1 loop
      nx := nx || jsonb_build_object(e.key, greatest(coalesce((nx->>e.key)::bigint, 0), e.value));
    end loop;
    mp := '{}'; remap := '[]';
    select coalesce(max(seq), 0) into sq from ops;
    frst := sq + 1;
    for o in select * from jsonb_array_elements(coalesce(req->'ops', '[]'::jsonb)) loop
      tb := o->>'tbl'; kk := o->>'k'; d := o->'data';
      if tb = any(idt) then
        k0 := kk;
        if mp ? tb and (mp->tb) ? kk then kk := mp->tb->>kk; end if;
        if o->>'op' = 'i' then
          -- a number is new only when no device has used it before (the floor of a device leaves out its own new rows)
          if k0::bigint <= coalesce((mx0->>tb)::bigint, 0) or (mp ? tb and (mp->tb) ? k0) then
            nid := greatest(coalesce((nx->>tb)::bigint, 0), coalesce((mx->>tb)::bigint, 0)) + 1;
            nx := nx || jsonb_build_object(tb, nid);
            remap := remap || jsonb_build_array(jsonb_build_object('tbl', tb, 'old', k0::bigint, 'new', nid));
            kk := nid::text;
          end if;
          mp := mp || jsonb_build_object(tb, coalesce(mp->tb, '{}'::jsonb) || jsonb_build_object(k0, kk));
          mx := mx || jsonb_build_object(tb, greatest(coalesce((mx->>tb)::bigint, 0), kk::bigint));
        end if;
        if d is not null and jsonb_typeof(d) = 'object' then
          if d ? 'id' then d := d || jsonb_build_object('id', kk::bigint); end if;
          for e in select key, value from jsonb_each(coalesce(fkm->tb, '{}'::jsonb)) loop
            pt := e.value #>> '{}';
            if d ? e.key and jsonb_typeof(d->e.key) <> 'null' and mp ? pt and (mp->pt) ? (d->>e.key) then
              d := d || jsonb_build_object(e.key, (mp->pt->>(d->>e.key))::bigint);
            end if;
          end loop;
        end if;
      end if;
      sq := sq + 1;
      insert into ops values (sq, now_ms, coalesce(req->>'device', ''), tb, kk, o->>'op', d);
    end loop;
    -- a number used twice in the list (a line written, removed and written again) stands for its last use
    select coalesce(jsonb_agg(z.x order by z.n), '[]'::jsonb) into remap
      from (select distinct on (y.x->>'tbl', y.x->>'old') y.x, y.n from jsonb_array_elements(remap) with ordinality y(x, n)
            order by y.x->>'tbl', y.x->>'old', y.n desc) z;
    update kv set v = mx where k = 'idmax';
    r := jsonb_build_object('ok', true, 'from', frst, 'last', sq, 'remap', remap);
    if coalesce(req->>'batch', '') <> '' then
      insert into ops_batches (batch, ans) values (req->>'batch', r) on conflict do nothing;
      delete from ops_batches where t < now() - interval '2 days';
    end if;
    return r;
  when 'ops_pull' then
    since := greatest(coalesce(nullif(req->>'since', '')::bigint, 0), 0);
    select coalesce(jsonb_agg(jsonb_build_object('seq', x.seq, 'dev', x.dev, 'tbl', x.tbl, 'k', x.k, 'op', x.op, 'data', x.data) order by x.seq), '[]'::jsonb),
           coalesce(max(x.seq), since) into r, cur
      from (select * from ops where seq > since order by seq limit 1000) x;
    select coalesce(max(seq), 0) into sq from ops;
    return jsonb_build_object('ok', true, 'ops', r, 'last', cur, 'more', sq > cur, 'top', sq);

  -- ---------------------------------------------------------- the clinic program
  when 'push' then
    for r in select * from jsonb_array_elements(coalesce(req->'rows', '[]'::jsonb)) loop
      n := n + _upsert(r, 'clinic');
    end loop;
    return jsonb_build_object('ok', true, 'accepted', n);
  when 'pull' then
    since := coalesce(nullif(req->>'since', '')::bigint, 0);   -- the last 2 minutes again, as before
    select coalesce(max(srv_ts), since), coalesce(jsonb_agg(to_jsonb(x) order by srv_ts), '[]'::jsonb) into cur, r
      from appts x where srv_ts > since - 120000;
    return jsonb_build_object('ok', true, 'rows', r, 'cursor', greatest(cur, since));
  when 'patients' then
    delete from patients where true;
    insert into patients (id, name, age, phone, area, nm)
      select pr->>0, pr->>1, pr->>2, pr->>3, pr->>4, _norm(pr->>1) from jsonb_array_elements(coalesce(req->'rows', '[]'::jsonb)) pr
      on conflict (id) do nothing;
    get diagnostics n = row_count;
    return jsonb_build_object('ok', true, 'count', n);
  when 'config' then
    update kv set v = jsonb_build_object('doctors', coalesce(req->'doctors', '[]'::jsonb), 'default', coalesce(req->>'default_doctor', ''),
      'prayers', coalesce(req->'prayers', '{}'::jsonb)) where k = 'config';
    return '{"ok":true}';
  when 'backup' then
    insert into backups (name, data) values (coalesce(req->>'name', 'clinic.db'), req->>'data')
      on conflict (name) do update set data = excluded.data, t = now();
    delete from backups where name not in (select name from backups order by t desc limit 7);
    return jsonb_build_object('ok', true, 'name', req->>'name');
  when 'backups' then
    return jsonb_build_object('ok', true, 'list', (select coalesce(jsonb_agg(jsonb_build_object('name', name, 't', t, 'size', length(data)) order by t desc), '[]') from backups));
  when 'backup_get' then
    return jsonb_build_object('ok', true, 'name', req->>'name', 'data', (select data from backups where name = req->>'name'));

  -- ---------------------------------------------------------- the secretary's appointments screen
  when 'init' then
    return jsonb_build_object('ok', true, 'me', coalesce(req->>'me', 'mobile'), 'edit', true, 'clinic', coalesce(req->>'_clinic_name', 'عيادة أزهر وعلي'),
      'docs', cfg->'doctors', 'def_doc', coalesce(cfg->>'default', ''),
      'prayers', (select coalesce(jsonb_agg(jsonb_build_object('label', p->>0, 'time', p->>1, 'end', p->>2)), '[]') from jsonb_array_elements(coalesce(cfg->'prayers'->(req->>'date'), '[]')) p),
      'appts', _list(req->>'date'));
  when 'list' then return jsonb_build_object('ok', true, 'appts', _list(req->>'date'));
  when 'prayers' then
    return jsonb_build_object('ok', true, 'prayers', (select coalesce(jsonb_agg(jsonb_build_object('label', p->>0, 'time', p->>1, 'end', p->>2)), '[]') from jsonb_array_elements(coalesce(cfg->'prayers'->(req->>'date'), '[]')) p));
  when 'search' then           -- at most 7 names; the full list never leaves the server
    q := _norm(req->>'q');
    if length(q) < 2 then return '{"ok":true,"rows":[]}'; end if;
    w := string_to_array(q, ' ');
    return jsonb_build_object('ok', true, 'rows', (select coalesce(jsonb_agg(jsonb_build_array(id, name, age, phone, area)), '[]') from
      (select * from patients p where (select bool_and(strpos(p.nm, x) > 0) from unnest(w) x) order by name limit 7) t));
  when 'save' then
    r := req->'appt';
    if coalesce(r->>'uid', '') = '' then r := r || jsonb_build_object('uid', replace(gen_random_uuid()::text, '-', '')); end if;
    r := r || jsonb_build_object('updated_at', now_ms, 'deleted', case when r->>'deleted' in ('1', 'true') then '1' else '0' end);
    perform _upsert(r, coalesce(req->>'me', 'mobile'));
    return jsonb_build_object('ok', true, 'uid', r->>'uid', 'appts', _list(r->>'date'));
  when 'delete' then
    update appts set deleted = '1', updated_at = now_ms, srv_ts = _next_ts(), by = coalesce(req->>'me', 'mobile') where uid = req->>'uid';
    return jsonb_build_object('ok', true, 'appts', _list(req->>'date'));
  else
    return jsonb_build_object('ok', false, 'error', 'إجراء غير معروف');
  end case;
exception when others then
  return jsonb_build_object('ok', false, 'error', sqlerrm);
end $$;


-- the old entry point of Azher's clinic (its programs still call it directly): the same, in the public schema
create or replace function public.api(req jsonb) returns jsonb language plpgsql security definer set search_path = public as $$
begin
  return public._dental_api(req);
end $$;
revoke all on function public.api(jsonb) from public;
grant execute on function public.api(jsonb) to anon, authenticated;

-- ------------------------------------------------------------------ the one entry point
create or replace function public.api2(req jsonb) returns jsonb language plpgsql security definer set search_path = public as $$
declare
  c public.clinics; a text := coalesce(req->>'action', ''); res jsonb; tok text; dev jsonb; sch text; ccode text; pend text;
  now_ms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
begin
  -- ---------------------------------------------------------- the administrator (Azher)
  if a = 'admin_init' then               -- once: the administrator chooses his own code (only while none is set)
    if exists (select 1 from admin_kv where k = 'admin_hash') then return '{"ok":false,"error":"رمز المدير موجود"}'; end if;
    if length(coalesce(req->>'admin', '')) < 8 then return '{"ok":false,"error":"رمز المدير 8 أحرف على الأقل"}'; end if;
    insert into admin_kv values ('admin_hash', to_jsonb(public._sha(req->>'admin')));
    return '{"ok":true}';
  end if;
  if coalesce(req->>'admin', '') <> '' then
    if public._sha(req->>'admin') is distinct from (select v #>> '{}' from admin_kv where k = 'admin_hash') then
      perform pg_sleep(1);
      return '{"ok":false,"error":"رمز المدير غير صحيح"}';
    end if;
    case a
    when 'clinics' then
      return jsonb_build_object('ok', true, 'clinics', (select coalesce(jsonb_agg(jsonb_build_object('code', x.code, 'name', x.name, 'kind', x.kind, 'specialty', x.specialty,
        'active', x.active, 'profile', x.profile - 'activation' - 'activation_tok', 'devices', x.devices, 'created', x.created, 'note', x.note, 'has_token', x.token_hash is not null) order by x.created), '[]') from clinics x));
    when 'stats' then
      select * into c from clinics where clinics.code = req->>'code';
      if not found then return '{"ok":false,"error":"no such clinic"}'; end if;
      if c.kind <> 'med' then
        execute format('select jsonb_build_object(''appts'', (select count(*) from %1$I.appts), ''patients'', (select count(*) from %1$I.patients), '
          '''ops'', (select count(*) from %1$I.ops), ''files'', 0, ''files_mb'', 0, ''live_mb'', (select round(coalesce(sum(length(data)), 0) / 1048576.0, 1) from %1$I.live_parts), '
          '''lease'', (select v from %1$I.kv where k = ''lease''), ''backups'', ''[]''::jsonb, ''diag'', ''[]''::jsonb, ''pins'', (select v from %1$I.kv where k = ''pins_admin''))', c.schema_name) into res;
        return jsonb_build_object('ok', true, 'stats', res);
      end if;
      execute format('select jsonb_build_object(''appts'', (select count(*) from %1$I.appts), ''patients'', (select count(*) from %1$I.plist), '
        '''ops'', (select count(*) from %1$I.ops), ''files'', (select count(*) from %1$I.files), ''files_mb'', (select round(coalesce(sum(length(data)), 0) / 1048576.0, 1) from %1$I.files), '
        '''live_mb'', (select round(coalesce(sum(length(data)), 0) / 1048576.0, 1) from %1$I.live_parts), ''lease'', (select v from %1$I.kv where k = ''lease''), '
        '''backups'', (select coalesce(jsonb_agg(jsonb_build_object(''name'', name, ''t'', t, ''mb'', round(length(data) / 1048576.0, 1)) order by t desc), ''[]'') from %1$I.backups), '
        '''diag'', (select coalesce(jsonb_agg(to_jsonb(x) order by x.id desc), ''[]'') from (select * from %1$I.diag order by id desc limit 60) x), '
        '''pins'', (select v from %1$I.kv where k = ''pins_admin''))', c.schema_name) into res;
      return jsonb_build_object('ok', true, 'stats', res);
    when 'create' then                   -- a new clinic: its tables, its sync code and its activation code
      ccode := lower(regexp_replace(coalesce(req->>'code', ''), '[^a-zA-Z0-9]', '', 'g'));
      if length(ccode) < 2 or exists (select 1 from clinics where clinics.code = ccode) then return '{"ok":false,"error":"رمز العيادة مستعمل أو قصير"}'; end if;
      sch := 'c_' || ccode;
      tok := public._tok();
      if req->>'kind' = 'dental' then perform public._mk_dental(sch, tok); else perform public._mk_med(sch); end if;
      pend := upper(substr(md5(random()::text), 1, 4) || '-' || substr(md5(random()::text), 1, 4));
      insert into clinics (code, name, kind, specialty, schema_name, token_hash, profile, note)
        values (ccode, coalesce(req->>'name', ccode), case when req->>'kind' = 'dental' then 'dental' else 'med' end,
                case when req->>'kind' = 'dental' then 'dental' else coalesce(nullif(req->>'specialty', ''), 'internal') end, sch, public._sha(tok),
                coalesce(req->'profile', '{}') || jsonb_build_object('activation', public._sha(pend), 'activation_tok', tok), req->>'note');
      return jsonb_build_object('ok', true, 'code', ccode, 'activation', pend);
    when 'set' then                      -- name / profile / active / specialty / note
      update clinics set name = coalesce(req->>'name', name), specialty = coalesce(req->>'specialty', specialty), active = coalesce((req->>'active')::boolean, active),
        profile = case when req ? 'profile' then ((req->'profile') - 'activation' - 'activation_tok')
                       || jsonb_strip_nulls(jsonb_build_object('activation', clinics.profile->'activation', 'activation_tok', clinics.profile->'activation_tok'))
                       else clinics.profile end,
        note = coalesce(req->>'note', note) where clinics.code = req->>'code';
      return jsonb_build_object('ok', found);
    when 'new_code' then                 -- a lost or stolen PC: a new sync code; the old one stops; a new activation code for the PCs
      tok := public._tok();
      pend := upper(substr(md5(random()::text), 1, 4) || '-' || substr(md5(random()::text), 1, 4));
      update clinics set token_hash = public._sha(tok), profile = profile || jsonb_build_object('activation', public._sha(pend), 'activation_tok', tok)
        where clinics.code = req->>'code';
      if not found then return '{"ok":false,"error":"no such clinic"}'; end if;
      return jsonb_build_object('ok', true, 'activation', pend);
    when 'backup_get' then
      select * into c from clinics where clinics.code = req->>'code';
      execute format('select data from %I.backups where name = $1', c.schema_name) into tok using req->>'name';
      return jsonb_build_object('ok', true, 'data', tok);
    when 'live_get' then                 -- the newest full copy of a clinic (gzip, base64)
      select * into c from clinics where clinics.code = req->>'code';
      execute format('select string_agg(data, '''' order by i) from %1$I.live_parts where seq = (select (v->>''seq'')::int from %1$I.kv where k = ''lease'')', c.schema_name) into tok;
      return jsonb_build_object('ok', true, 'data', tok);
    when 'page' then                     -- the admin app (APK) loads this page at every start: no reinstall for updates
      return jsonb_build_object('ok', true, 'html', (select v #>> '{}' from admin_kv where k = 'admin_page'), 'ver', (select v #>> '{}' from admin_kv where k = 'admin_page_ver'));
    when 'adopt_dental' then             -- Azher's clinic: already here (public schema, function api); it only joins the list
      if exists (select 1 from clinics where schema_name = 'public') then return '{"ok":false,"error":"already"}'; end if;
      insert into clinics (code, name, kind, specialty, schema_name, token_hash)
        values (coalesce(nullif(req->>'code', ''), 'azher'), coalesce(req->>'name', 'عيادة أزهر وعلي'), 'dental', 'dental', 'public',
                public._sha((select v #>> '{}' from public.kv where k = 'token')));
      return '{"ok":true}';
    when 'set_pins' then                 -- the administrator chooses the PINs: [{name, role, pin}]; he can see them later
      select * into c from clinics where clinics.code = req->>'code';
      if not found then return '{"ok":false,"error":"no such clinic"}'; end if;
      execute format('insert into %I.kv values (''pins_admin'', $1) on conflict (k) do update set v = excluded.v', c.schema_name) using coalesce(req->'users', '[]');
      if c.kind = 'dental' then          -- the dental phone app checks these at once
        tok := left(public._tok(), 16);
        execute format('insert into %I.kv values (''pins'', $1) on conflict (k) do update set v = excluded.v', c.schema_name) using
          jsonb_build_object('salt', tok,
            'doctor', (select public._sha(tok || (u->>'pin')) from jsonb_array_elements(coalesce(req->'users', '[]')) u where u->>'role' = 'doctor' and coalesce(u->>'pin', '') <> '' limit 1),
            'secretary', (select public._sha(tok || (u->>'pin')) from jsonb_array_elements(coalesce(req->'users', '[]')) u where u->>'role' = 'secretary' and coalesce(u->>'pin', '') <> '' limit 1));
      end if;
      return '{"ok":true}';
    when 'reset_pins' then               -- a forgotten PIN: the clinic program asks for a new one at the next start
      select * into c from clinics where clinics.code = req->>'code';
      update clinics set profile = profile || jsonb_build_object('reset_pins', now_ms) where clinics.code = req->>'code';
      return jsonb_build_object('ok', found);
    else
      return '{"ok":false,"error":"إجراء غير معروف"}';
    end case;
  end if;

  -- ---------------------------------------------------------- a new PC: the activation code gives it the sync code (once per code)
  if a = 'activate' then
    for c in select * from clinics where active loop
      if c.profile->>'activation' = public._sha(upper(trim(coalesce(req->>'code', '')))) then
        return jsonb_build_object('ok', true, 'clinic', c.code, 'name', c.name, 'specialty', c.specialty, 'kind', c.kind, 'token', c.profile->>'activation_tok', 'profile', c.profile - 'activation' - 'activation_tok');
      end if;
    end loop;
    perform pg_sleep(1);
    return '{"ok":false,"error":"رمز التفعيل غير صحيح"}';
  end if;

  -- ---------------------------------------------------------- a clinic: its sync code, or its phone page (clinic + PIN session)
  if coalesce(req->>'token', '') <> '' then
    select * into c from clinics where token_hash = public._sha(req->>'token');
  elsif (a = 'rpc' or coalesce(req->>'pin', '') <> '') and coalesce(req->>'clinic', '') <> '' then
    select * into c from clinics where clinics.code = req->>'clinic';
  end if;
  if c.code is null then return '{"ok":false,"error":"Wrong sync token"}'; end if;
  if not c.active then return '{"ok":false,"error":"هذه العيادة موقوفة — اتصل بالمدير","stopped":true}'; end if;
  if coalesce(req->>'pc', '') <> '' and now_ms - coalesce((c.devices->(req->>'pc')->>'t')::bigint, 0) > 60000 then   -- last seen (once a minute)
    update clinics set devices = devices || jsonb_build_object(req->>'pc', jsonb_build_object('name', coalesce(req->>'name', ''), 'ver', coalesce(req->>'ver', c.devices->(req->>'pc')->>'ver', ''), 't', now_ms))
      where clinics.code = c.code;
  end if;
  perform pg_advisory_xact_lock(hashtext(c.schema_name));    -- one request at a time per clinic
  perform set_config('search_path', c.schema_name || ',public', true);
  if c.kind = 'med' then
    res := public._med_api(req, c.name);
  else
    res := public._dental_api(req || jsonb_build_object('_clinic_name', c.name));              -- the dental program (Azher's clinic): its own function, in its own schema
  end if;
  if a = 'ping' then
    execute format('select v from %I.kv where k = ''pins_admin''', c.schema_name) into dev;
    res := res || jsonb_build_object('profile', c.profile - 'activation' - 'activation_tok', 'code', c.code, 'specialty', c.specialty, 'pins_admin', dev);
  end if;
  return res;
exception when others then
  return jsonb_build_object('ok', false, 'error', sqlerrm);
end $$;

revoke all on function public.api2(jsonb) from public;
grant execute on function public.api2(jsonb) to anon, authenticated;
revoke all on function public._mk_dental(text, text), public._dental_api(jsonb), public._upsert(jsonb, text), public._list(text), public._norm(text) from public, anon, authenticated;
revoke all on function public._mk_med(text), public._med_api(jsonb, text), public._med_rpc(text, jsonb, text), public._med_upsert(jsonb, text),
  public._med_claim(text, text), public._med_lease(), public._med_day(text), public._next_ts(), public._sha(text), public._tok() from public, anon, authenticated;
