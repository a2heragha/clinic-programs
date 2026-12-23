-- APPLIED 23/12/2026 16:25. Admin app: «👁 Show the activation code» and «🔁 New activation code (devices keep working)».
-- 1) api2 keeps the activation code itself in clinics.profile.activation_code (never sent to the clinics' programs)
do $mig$
declare d text; n int;
begin
  d := pg_get_functiondef('public.api2'::regproc);
  n := (length(d) - length(replace(d, $a$jsonb_build_object('activation', public._sha(pend), 'activation_tok', tok)$a$, ''))) / length($a$jsonb_build_object('activation', public._sha(pend), 'activation_tok', tok)$a$);
  if n <> 2 then raise exception 'create/new_code pattern found % times', n; end if;
  d := replace(d, $a$jsonb_build_object('activation', public._sha(pend), 'activation_tok', tok)$a$,
                  $a$jsonb_build_object('activation', public._sha(pend), 'activation_tok', tok, 'activation_code', pend)$a$);
  if position($a$- 'activation' - 'activation_tok'$a$ in d) = 0 then raise exception 'strip pattern missing'; end if;
  d := replace(d, $a$- 'activation' - 'activation_tok'$a$, $a$- 'activation' - 'activation_tok' - 'activation_code'$a$);
  if position($a$'activation_tok', clinics.profile->'activation_tok'))$a$ in d) = 0 then raise exception 'set pattern missing'; end if;
  d := replace(d, $a$'activation_tok', clinics.profile->'activation_tok'))$a$,
                  $a$'activation_tok', clinics.profile->'activation_tok', 'activation_code', clinics.profile->'activation_code'))$a$);
  if position($a$when 'new_code' then$a$ in d) = 0 then raise exception 'new_code missing'; end if;
  d := replace(d, $a$when 'new_code' then$a$, $a$when 'show_code' then -- the clinic's current activation code (made since 23/12/2026)
      select * into c from clinics where clinics.code = req->>'code';
      if not found then return '{"ok":false,"error":"no such clinic"}'; end if;
      return jsonb_build_object('ok', true, 'activation', c.profile->>'activation_code');
    when 'new_activation' then -- a new activation code for new devices; the sync code and the linked devices stay as they are
      pend := upper(substr(md5(random()::text), 1, 4) || '-' || substr(md5(random()::text), 1, 4));
      update clinics set profile = profile || jsonb_build_object('activation', public._sha(pend), 'activation_code', pend) where clinics.code = req->>'code';
      if not found then return '{"ok":false,"error":"no such clinic"}'; end if;
      return jsonb_build_object('ok', true, 'activation', pend);
    when 'new_code' then$a$);
  execute d;
end
$mig$;

-- 2) the admin page (loaded by the admin app at every start): the two buttons
do $pg$
declare h text;
begin
  h := (select v #>> '{}' from admin_kv where k = 'admin_page');
  if position('<button id="code">🔑 رمز جديد</button>' in h) = 0 then raise exception 'button anchor missing'; end if;
  h := replace(h, '<button id="code">🔑 رمز جديد</button>',
    '<button id="showc">👁 إظهار رمز التفعيل</button> <button id="newact">🔁 رمز تفعيل جديد (الأجهزة تبقى تعمل)</button> <button id="code">🔑 رمز جديد</button>');
  if position('$(''#pins'').onclick = async' in h) = 0 then raise exception 'script anchor missing'; end if;
  h := replace(h, '$(''#pins'').onclick = async', $js$$('#showc').onclick = async () => { try { const r = await adm('show_code', { code: c.code }); if (!r.activation) return msg('هذا الرمز صُنع قبل ميزة الإظهار ولا يمكن قراءته — اضغط «🔁 رمز تفعيل جديد» مرة واحدة (الأجهزة المربوطة لا تتأثر)'); showCode(c.name, r.activation, 'رمز التفعيل الحالي'); } catch (e) { msg(e.message); } };
  $('#newact').onclick = async () => { if (!confirm('رمز تفعيل جديد للأجهزة الجديدة فقط — الأجهزة المربوطة تبقى تعمل، والرمز السابق لا يفعّل جهازاً جديداً بعد الآن. متابعة؟')) return; try { const r = await adm('new_activation', { code: c.code }); showCode(c.name, r.activation, 'رمز تفعيل جديد'); } catch (e) { msg(e.message); } };
  $('#pins').onclick = async$js$);
  h := replace(h, 'لا يُعرض الرمز مرة ثانية. إن ضاع: «رمز جديد» من صفحة العيادة.', 'يمكن إظهاره لاحقاً من صفحة العيادة: «👁 إظهار رمز التفعيل».');
  h := replace(h, 'const PAGE_VER = ''2026-12-21d''', 'const PAGE_VER = ''2026-12-23a''');
  update admin_kv set v = to_jsonb(h) where k = 'admin_page';
  update admin_kv set v = to_jsonb('2026-12-23a'::text) where k = 'admin_page_ver';
end
$pg$;
