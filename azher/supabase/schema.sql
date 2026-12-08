-- عيادة أزهر وعلي — قاعدة بيانات Supabase (بدل Google Apps Script)
-- تُشغَّل مرة واحدة في SQL Editor. التشغيل مرة ثانية آمن (لا يحذف بيانات).
-- كل الوصول عبر الدالة api(req) مع رمز المزامنة؛ الجداول مقفلة (RLS بلا سياسات).

create table if not exists appts (
  uid text primary key, date text, time text, name text, age text, phone text, area text, work text, note text,
  status text, patient_id text, updated_at bigint not null default 0, deleted text not null default '0',
  srv_ts bigint not null default 0, by text, doctor text);
create index if not exists appts_srv on appts(srv_ts);
create index if not exists appts_date on appts(date);

create table if not exists patients (id text primary key, name text, age text, phone text, area text, nm text);
create table if not exists kv (k text primary key, v jsonb);
create table if not exists live_parts (seq int not null, i int not null, data text not null, primary key (seq, i));
create table if not exists backups (name text primary key, t timestamptz not null default now(), data text not null);
-- several devices at the same time (opsync.py): every change of every device, numbered in one order
create table if not exists ops (seq bigint primary key, t bigint, dev text, tbl text, k text, op text, data jsonb);
create table if not exists ops_batches (batch text primary key, t timestamptz not null default now(), ans jsonb);

alter table appts enable row level security;
alter table patients enable row level security;
alter table kv enable row level security;
alter table live_parts enable row level security;
alter table backups enable row level security;
alter table ops enable row level security;
alter table ops_batches enable row level security;
revoke all on appts, patients, kv, live_parts, backups, ops, ops_batches from anon, authenticated;

insert into kv values ('token', to_jsonb(replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''))) on conflict do nothing;
insert into kv values ('lease', '{}'::jsonb) on conflict do nothing;
insert into kv values ('config', '{}'::jsonb) on conflict do nothing;
insert into kv values ('last_ts', '0'::jsonb) on conflict do nothing;
insert into kv values ('idmax', '{}'::jsonb) on conflict do nothing;
insert into kv values ('pin_fail', '{"n":0,"t":0}'::jsonb) on conflict do nothing;
-- kv 'pins' = {"salt": "...", "doctor": sha256hex(salt || pin), "secretary": ...} — set from the clinic program, never the PINs themselves

create or replace function _norm(s text) returns text language sql immutable as $$
  select regexp_replace(translate(trim(coalesce(s, '')), 'أإآٱةى', 'ااااهي'), '\s+', ' ', 'g')
$$;

create or replace function _next_ts() returns bigint language plpgsql as $$
declare t bigint;
begin
  select greatest((extract(epoch from clock_timestamp()) * 1000)::bigint, (v #>> '{}')::bigint + 1) into t from kv where k = 'last_ts';
  update kv set v = to_jsonb(t) where k = 'last_ts';
  return t;
end $$;

-- upsert one appointment by uid; the newer updated_at wins
create or replace function _upsert(o jsonb, who text) returns int language plpgsql as $$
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
create or replace function _list(d text) returns jsonb language sql as $$
  with o as (select jsonb_array_elements(coalesce((select v->'doctors' from kv where k = 'config'), '[]'::jsonb)) ->> 0 as code),
       ord as (select code, row_number() over () as n from o)
  select coalesce(jsonb_agg(to_jsonb(a) - 'srv_ts' order by
           case when coalesce(a.doctor, '') = '' then 999 else coalesce((select n from ord where ord.code = a.doctor), 900) end,
           a.doctor, coalesce(nullif(a.time, ''), '99:99')), '[]'::jsonb)
  from appts a where a.date = d and a.deleted <> '1'
$$;

create or replace function api(req jsonb) returns jsonb language plpgsql security definer set search_path = public as $$
declare
  a text := coalesce(req->>'action', '');
  now_ms bigint := (extract(epoch from clock_timestamp()) * 1000)::bigint;
  L jsonb; cfg jsonb; n int := 0; r jsonb; cur bigint; since bigint; parts int; part int; s int; w text[]; q text;
  role text := ''; pv jsonb; fv jsonb; h text;
  mx jsonb; mp jsonb; remap jsonb; idt text[]; fkm jsonb; o jsonb; d jsonb; tb text; kk text; nid bigint; e record; pt text; sq bigint; frst bigint;
begin
  perform pg_advisory_xact_lock(4711);        -- one request at a time (like the script lock)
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
  when 'ping' then return jsonb_build_object('ok', true, 'clinic', 'عيادة أزهر وعلي', 'now', now_ms);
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
    mp := '{}'; remap := '[]';
    select coalesce(max(seq), 0) into sq from ops;
    frst := sq + 1;
    for o in select * from jsonb_array_elements(coalesce(req->'ops', '[]'::jsonb)) loop
      tb := o->>'tbl'; kk := o->>'k'; d := o->'data';
      if tb = any(idt) then
        if mp ? tb and (mp->tb) ? kk then kk := mp->tb->>kk; end if;
        if o->>'op' = 'i' then
          -- a number is new only when no device has used it before (the floor of a device leaves out its own new rows)
          if kk::bigint <= coalesce((mx->>tb)::bigint, 0) then
            nid := coalesce((mx->>tb)::bigint, 0) + 1;
            mp := mp || jsonb_build_object(tb, coalesce(mp->tb, '{}'::jsonb) || jsonb_build_object(o->>'k', nid::text));
            remap := remap || jsonb_build_array(jsonb_build_object('tbl', tb, 'old', (o->>'k')::bigint, 'new', nid));
            kk := nid::text;
          end if;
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
    return jsonb_build_object('ok', true, 'me', coalesce(req->>'me', 'mobile'), 'edit', true, 'clinic', 'عيادة أزهر وعلي',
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

revoke all on function api(jsonb) from public;
grant execute on function api(jsonb) to anon, authenticated;
revoke all on function _upsert(jsonb, text), _list(text), _next_ts(), _norm(text) from public, anon, authenticated;

select 'تم ✓  رمز المزامنة: ' || (v #>> '{}') as result from kv where k = 'token';
