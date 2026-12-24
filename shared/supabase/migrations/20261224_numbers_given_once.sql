-- 24/12/2026 — how the server gives numbers to the new rows of a device (ops_push, medical and dental clinics).
-- Before: a number given to one waiting row could be the old number of the next waiting row («97 → 98, 98 → 99»), and a number
-- used twice in one list got two answers. The programs changed their rows one after the other and mixed them up: rows of one
-- patient under the number of another. Now a number is given once, always above every number of the list, and answered once.
-- Also: ops_pull says when an appointment was last changed; the measures taken by the secretary go with the appointment.
-- (The functions are changed in place, piece by piece; every piece must be found exactly once, otherwise nothing is changed.)
do $mig$
declare f text; def text; sfx text; pieces text[]; i int; n int;
begin
  foreach f in array array['public._med_api(jsonb, text)', 'public._dental_api(jsonb)'] loop
    def := replace(pg_get_functiondef(f::regprocedure), chr(13), '');
    sfx := case when f like '%dental%' then '::jsonb' else '' end;
    pieces := array[
      '  mx jsonb; mp jsonb; remap jsonb;',
      '  mx jsonb; mx0 jsonb; nx jsonb; k0 text; mp jsonb; remap jsonb;',

      E'    mp := ''{}''; remap := ''[]'';\n    select coalesce(max(seq), 0) into sq from ops;\n',
      E'    -- A number is given once, for ever, and the numbers given here lie above every number of this list: so none of them is at the\n'
      || E'    -- same time the old number of another row that waits in it (a device that changed its rows one after the other mixed them up)\n'
      || E'    mx0 := mx; nx := mx;\n'
      || E'    for e in select x->>''tbl'' as key, max((x->>''k'')::bigint) as value from jsonb_array_elements(coalesce(req->''ops'', ''[]''' || sfx || E')) x\n'
      || E'             where x->>''op'' = ''i'' and x->>''tbl'' = any(idt) group by 1 loop\n'
      || E'      nx := nx || jsonb_build_object(e.key, greatest(coalesce((nx->>e.key)::bigint, 0), e.value));\n'
      || E'    end loop;\n'
      || E'    mp := ''{}''; remap := ''[]'';\n    select coalesce(max(seq), 0) into sq from ops;\n',

      E'        if mp ? tb and (mp->tb) ? kk then kk := mp->tb->>kk; end if;\n',
      E'        k0 := kk;\n        if mp ? tb and (mp->tb) ? kk then kk := mp->tb->>kk; end if;\n',

      E'          if kk::bigint <= coalesce((mx->>tb)::bigint, 0) then\n'
      || E'            nid := coalesce((mx->>tb)::bigint, 0) + 1;\n'
      || E'            mp := mp || jsonb_build_object(tb, coalesce(mp->tb, ''{}''' || sfx || E') || jsonb_build_object(o->>''k'', nid::text));\n'
      || E'            remap := remap || jsonb_build_array(jsonb_build_object(''tbl'', tb, ''old'', (o->>''k'')::bigint, ''new'', nid));\n'
      || E'            kk := nid::text;\n'
      || E'          end if;\n',
      E'          if k0::bigint <= coalesce((mx0->>tb)::bigint, 0) or (mp ? tb and (mp->tb) ? k0) then\n'
      || E'            nid := greatest(coalesce((nx->>tb)::bigint, 0), coalesce((mx->>tb)::bigint, 0)) + 1;\n'
      || E'            nx := nx || jsonb_build_object(tb, nid);\n'
      || E'            remap := remap || jsonb_build_array(jsonb_build_object(''tbl'', tb, ''old'', k0::bigint, ''new'', nid));\n'
      || E'            kk := nid::text;\n'
      || E'          end if;\n'
      || E'          mp := mp || jsonb_build_object(tb, coalesce(mp->tb, ''{}''' || sfx || E') || jsonb_build_object(k0, kk));\n',

      E'    update kv set v = mx where k = ''idmax'';\n    r := jsonb_build_object(''ok'', true, ''from'', frst,',
      E'    -- a number used twice in the list (a line written, removed and written again) stands for its last use\n'
      || E'    select coalesce(jsonb_agg(z.x order by z.n), ''[]''' || sfx || E') into remap\n'
      || E'      from (select distinct on (y.x->>''tbl'', y.x->>''old'') y.x, y.n from jsonb_array_elements(remap) with ordinality y(x, n)\n'
      || E'            order by y.x->>''tbl'', y.x->>''old'', y.n desc) z;\n'
      || E'    update kv set v = mx where k = ''idmax'';\n    r := jsonb_build_object(''ok'', true, ''from'', frst,'];
    if sfx = '' then
      pieces := pieces || array[
        E'''more'', sq > cur, ''top'', sq);\n',
        E'''more'', sq > cur, ''top'', sq,\n      ''appts'', (select coalesce(max(srv_ts), 0) from appts));      -- when an appointment was last changed: fetched only when there is something new\n'];
    end if;
    for i in 1 .. array_length(pieces, 1) / 2 loop
      n := (length(def) - length(replace(def, pieces[2 * i - 1], ''))) / length(pieces[2 * i - 1]);
      if n <> 1 then raise exception '%: piece % found % times', f, i, n; end if;
      def := replace(def, pieces[2 * i - 1], pieces[2 * i]);
    end loop;
    execute def;
  end loop;
  def := replace(pg_get_functiondef('public._med_upsert(jsonb, text)'::regprocedure), chr(13), '');
  if def not like '%''hold'',''reminded''] loop%' then raise exception '_med_upsert: the list was not found'; end if;
  execute replace(def, '''hold'',''reminded''] loop', '''hold'',''reminded'',''bp_sys'',''bp_dia'',''rbs''] loop');
end $mig$;
