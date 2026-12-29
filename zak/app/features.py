"""Clinic add-ons: chronic-disease registries, clinic statistics, backup list/restore,
and the optional AI helpers (lab-sheet reading, visit summary) that need an Anthropic API key."""
import threading
import os, re, json, base64, datetime, http.client, socket, sqlite3, urllib.request, urllib.error

# ------------------------------------------------------------------ conditions recognised from chronic list + diagnoses
COND = {
    'dm':      ('Diabetes', r'diabet|\bt[12]?dm\b|\bdm\b|\bniddm\b|\biddm\b|gestational dm'),
    'htn':     ('Hypertension', r'hypertens|\bhtn\b|\bht\b'),
    'ckd':     ('Chronic kidney disease', r'\bckd\b|chronic kidney|renal impairment|renal failure|nephropathy|\besrd\b|\beskd\b|dialysis'),
    'lipid':   ('Dyslipidaemia', r'lipid|cholesterol|hypertriglycerid'),
    'ihd':     ('Ischaemic heart disease', r'\bihd\b|ischaemic heart|ischemic heart|angina|\bcad\b|\bmi\b|myocardial infarction|\bpci\b|cabg|\bacs\b'),
    'hf':      ('Heart failure', r'heart failure|\bhf\b|hfref|hfpef|cardiomyopathy'),
    'af':      ('Atrial fibrillation', r'atrial fibrillation|\baf\b'),
    'thyroid': ('Hypothyroidism', r'hypothyroid|hashimoto|thyroidectomy'),
    'asthma':  ('Asthma / COPD', r'asthma|\bcopd\b|bronchiectasis'),
}


NOT_DM = re.compile(r'gestational|\bgdm\b|pre-?diabet|insulin resistance|impaired (fasting|glucose)', re.I)


def cond_regex(key):
    rx = re.compile(COND[key][1], re.I)
    if key != 'dm':
        return rx

    class _DM:   # diabetes, but not gestational diabetes / prediabetes
        @staticmethod
        def search(text):
            return any(rx.search(l) and not NOT_DM.search(l) for l in (text or '').split('\n'))
    return _DM


def lab_latest(conn, pids):
    """{pid: {code: (date, value)}} for the latest numeric value of every code."""
    out = {}
    q = 'SELECT patient_id, code, date, value FROM labs WHERE value IS NOT NULL ORDER BY date, id'
    for r in conn.execute(q):
        if r[0] in pids:
            out.setdefault(r[0], {})[r[1]] = (r[2], r[3])
    return out


def egfr(cr, age, sex):
    if not cr or not age or sex not in ('M', 'F'):
        return None
    f = sex == 'F'
    k, a = (0.7, -0.241) if f else (0.9, -0.302)
    return 142 * min(cr / k, 1) ** a * max(cr / k, 1) ** -1.2 * 0.9938 ** age * (1.012 if f else 1)


def days_since(iso, today):
    try:
        return (today - datetime.date.fromisoformat(iso[:10])).days
    except Exception:
        return None


def registry(conn, cond):
    if cond not in COND:
        cond = 'dm'
    rx = cond_regex(cond)
    today = datetime.date.today()
    # patients with the condition: chronic list, or any visit diagnosis
    pids = set()
    for r in conn.execute('SELECT id, chronic FROM patients'):
        if r[1] and rx.search(r[1]):
            pids.add(r[0])
    for r in conn.execute("SELECT DISTINCT patient_id, diagnosis FROM visits WHERE diagnosis IS NOT NULL AND diagnosis != ''"):
        if rx.search(r[1]):
            pids.add(r[0])
    if not pids:
        return {'cond': cond, 'label': COND[cond][0], 'rows': []}
    labs = lab_latest(conn, pids)
    lastv, bp = {}, {}
    for r in conn.execute('SELECT patient_id, date, follow_up, bp_sys, bp_dia FROM visits ORDER BY date, id'):
        if r[0] in pids:
            lastv[r[0]] = (r[1], r[2])
            if r[3]:
                bp[r[0]] = (r[1], r[3], r[4])
    ihd = cond_regex('ihd')
    rows = []
    for p in conn.execute('SELECT id, name, phone, gender, birth_year, chronic FROM patients WHERE id IN (%s)' % ','.join(map(str, pids))):
        pid = p['id']
        L = labs.get(pid, {})
        age = today.year - p['birth_year'] if p['birth_year'] else None
        lv = lastv.get(pid, (None, None))
        row = {'id': pid, 'name': p['name'], 'phone': p['phone'], 'age': age, 'last_visit': lv[0], 'follow_up': lv[1],
               'hba1c': L.get('HBA1C'), 'ldl': L.get('LDL'), 'creat': L.get('CREAT'), 'uacr': L.get('UACR'), 'tsh': L.get('TSH'), 'k': L.get('K'),
               'bp': bp.get(pid), 'flags': [], 'due': []}
        cr = L.get('CREAT')
        if cr and age:
            e = egfr(cr[1], age, p['gender'])
            row['egfr'] = (cr[0], round(e)) if e else None
        ldl_target = 70 if (p['chronic'] and ihd.search(p['chronic'])) or cond in ('ihd', 'dm') else 100
        # targets
        if cond == 'dm' and row['hba1c'] and row['hba1c'][1] > 7:
            row['flags'].append('HbA1c %.1f > 7' % row['hba1c'][1])
        if cond in ('dm', 'lipid', 'ihd') and row['ldl'] and row['ldl'][1] > ldl_target:
            row['flags'].append('LDL %d > %d' % (row['ldl'][1], ldl_target))
        if cond in ('htn', 'dm', 'ckd', 'ihd', 'hf') and row['bp'] and (row['bp'][1] >= 140 or (row['bp'][2] or 0) >= 90):
            row['flags'].append('BP %s/%s' % (row['bp'][1], row['bp'][2] or '?'))
        if cond == 'thyroid' and row['tsh'] and not (0.4 <= row['tsh'][1] <= 4.5):
            row['flags'].append('TSH %.2f' % row['tsh'][1])
        if cond == 'ckd' and row.get('egfr') and row['egfr'][1] < 30:
            row['flags'].append('eGFR %d' % row['egfr'][1])
        # tests due
        def due(key, code, days, label):
            v = L.get(code)
            d = days_since(v[0], today) if v else None
            if d is None or d > days:
                row['due'].append(label + (' (never)' if d is None else ' (%d mo)' % (d // 30)))
        if cond == 'dm':
            due('a1c', 'HBA1C', 100, 'HbA1c'); due('uacr', 'UACR', 400, 'UACR'); due('ldl', 'LDL', 400, 'Lipids'); due('cr', 'CREAT', 400, 'Creatinine')
        elif cond == 'htn':
            due('cr', 'CREAT', 400, 'Creatinine'); due('k', 'K', 400, 'Potassium')
        elif cond == 'ckd':
            due('cr', 'CREAT', 190, 'Creatinine'); due('uacr', 'UACR', 400, 'UACR'); due('hb', 'HB', 400, 'Hb')
        elif cond in ('lipid', 'ihd'):
            due('ldl', 'LDL', 400, 'Lipids')
        elif cond == 'thyroid':
            due('tsh', 'TSH', 400, 'TSH')
        dv = days_since(lv[0], today) if lv[0] else None
        row['lost'] = dv is not None and dv > 180
        row['missed_fu'] = bool(lv[1] and lv[1] < today.isoformat())
        rows.append(row)
    rows.sort(key=lambda r: (r['last_visit'] or ''), reverse=True)
    return {'cond': cond, 'label': COND[cond][0], 'rows': rows}


def registry_counts(conn):
    out = {}
    chronic = [(r[0], r[1] or '') for r in conn.execute('SELECT id, chronic FROM patients')]
    dx = [(r[0], r[1]) for r in conn.execute("SELECT DISTINCT patient_id, diagnosis FROM visits WHERE diagnosis IS NOT NULL AND diagnosis != ''")]
    for k in COND:
        rx = cond_regex(k)
        out[k] = len({i for i, c in chronic if rx.search(c)} | {i for i, d in dx if rx.search(d)})
    return out


# ------------------------------------------------------------------ statistics
def stats(conn, frm, to):
    q = lambda sql, *a: conn.execute(sql, a).fetchall()
    visits = q('SELECT date, patient_id FROM visits WHERE date BETWEEN ? AND ?', frm, to)
    first = dict(q('SELECT patient_id, MIN(date) FROM visits GROUP BY patient_id'))
    per_day, per_month, wd = {}, {}, [0] * 7
    new = 0
    for d, pid in visits:
        per_day[d] = per_day.get(d, 0) + 1
        per_month[d[:7]] = per_month.get(d[:7], 0) + 1
        try:
            wd[datetime.date.fromisoformat(d).weekday()] += 1
        except Exception:
            pass
        if first.get(pid) == d:
            new += 1
    dx = {}
    for (t,) in q("SELECT diagnosis FROM visits WHERE date BETWEEN ? AND ? AND diagnosis != ''", frm, to):
        for line in (t or '').split('\n'):
            k = line.strip()
            if k:
                dx[k.lower()] = (dx.get(k.lower(), (k, 0))[0], dx.get(k.lower(), (k, 0))[1] + 1)
    meds = {}
    for (line,) in q('SELECT m.line FROM visit_meds m JOIN visits v ON v.id=m.visit_id WHERE v.date BETWEEN ? AND ?', frm, to):
        w = re.split(r'\s+\d|\s+(tab|cap|amp|vial|syrup|inhaler|cream)\b', (line or '').strip(), 1, flags=re.I)[0].strip().upper()
        if w:
            meds[w] = meds.get(w, 0) + 1
    ap = q('SELECT status, COUNT(*) FROM appointments WHERE date BETWEEN ? AND ? AND COALESCE(deleted,0)=0 GROUP BY status', frm, to)
    apd = {(k or ''): n for k, n in ap}
    total_ap = sum(apd.values())
    return {'from': frm, 'to': to, 'visits': len(visits), 'patients': len({p for _, p in visits}), 'new': new,
            'per_day': sorted(per_day.items()), 'per_month': sorted(per_month.items()), 'weekday': wd,
            'top_dx': sorted(dx.values(), key=lambda x: -x[1])[:15], 'top_meds': sorted(meds.items(), key=lambda x: -x[1])[:15],
            'appts': {'total': total_ap, 'noshow': apd.get('noshow', 0), 'done': apd.get('done', 0) + apd.get('in', 0) + apd.get('waiting', 0)},
            'all_patients': conn.execute('SELECT COUNT(*) FROM patients').fetchone()[0]}


# ------------------------------------------------------------------ backups: list + restore
def backup_dirs(cfg, root):
    out = []
    for d in (cfg.get('backup_dir'), cfg.get('backup_dir2')):
        if d:
            out.append(d if os.path.isabs(d) else os.path.join(root, d))
    return out


def list_backups(cfg, root):
    items = []
    for d in backup_dirs(cfg, root):
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.startswith('clinic_') and f.endswith('.db') and os.path.getsize(os.path.join(d, f)) > 0:
                    p = os.path.join(d, f)
                    items.append({'name': f, 'dir': d, 'size': os.path.getsize(p),
                                  'time': datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime('%Y-%m-%d %H:%M')})
    items.sort(key=lambda x: x['time'], reverse=True)
    return items


def restore_backup(cfg, root, name, db_path, connect, do_backup):
    """Copy a backup over the live database (a safety copy of the current one is made first)."""
    if not re.fullmatch(r'clinic_[\w\-]+\.db', name or ''):
        raise ValueError('Bad backup name')
    src = None
    for d in backup_dirs(cfg, root):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            src = p
            break
    if not src:
        raise ValueError('Backup not found')
    # read the backup once into a temporary file and check that copy (never the original)
    tmp = db_path + '.restore-tmp'
    for x in (tmp, tmp + '-wal', tmp + '-shm'):
        if os.path.exists(x):
            os.remove(x)
    s = sqlite3.connect('file:%s?mode=ro' % src.replace('\\', '/'), uri=True)
    t = sqlite3.connect(tmp)
    try:
        s.backup(t)
        t.execute('PRAGMA journal_mode=DELETE')
        if t.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('This backup file is damaged')
        try:
            n = t.execute('SELECT COUNT(*) FROM patients').fetchone()[0]
        except sqlite3.Error:
            raise ValueError('This backup file is empty or not a clinic database')
        if not n:
            raise ValueError('This backup has no patients — choose another one')
        do_backup('before-restore')
        dst = connect(db_path)
        try:
            t.backup(dst)
        finally:
            dst.close()
    finally:
        s.close()
        t.close()
        for x in (tmp, tmp + '-wal', tmp + '-shm'):
            if os.path.exists(x):
                os.remove(x)
    return True


# ------------------------------------------------------------------ AI — Claude (Anthropic) or OpenAI, chosen per task by its model
API_URL = os.environ.get('CLINIC_AI_URL') or 'https://api.anthropic.com/v1/messages'
OPENAI_URL = os.environ.get('CLINIC_OPENAI_URL') or 'https://api.openai.com/v1'
DEFAULT_MODEL = 'claude-haiku-5-5'   # lab sheets are printed: the light model reads them well at ~1/20 of the price
KEYS = {}                            # {'anthropic': …, 'openai': …} — set from Settings before each AI job
USAGE_SINK = None                    # fn(task, model, tokens_in, tokens_out, seconds) — the per-task use shown in Settings
CTX = threading.local()              # .task: which service is asking (for the use count)

# $ per million tokens (in, out); speech: $ per minute. Prices of December 2026 — only for the estimates in Settings
PRICES = {'claude-haiku-5-5': (0.10, 0.50), 'claude-sonnet-5-5': (2, 10), 'claude-opus-5-5': (4, 20),
          'gpt-6-luna': (0.10, 0.50), 'gpt-6-sol': (2, 10), 'gpt-6-astra': (10, 50),
          'gpt-4o-mini-transcribe': 0.003, 'gpt-4o-transcribe': 0.006}


def is_openai(model):
    return str(model or '').startswith(('gpt-', 'o1', 'o3', 'o4', 'chatgpt'))


def set_keys(m):
    KEYS['anthropic'] = (m.get('ai_key') or '').strip()
    KEYS['openai'] = (m.get('ai_key_openai') or '').strip()


def has_key(m, model):
    return bool((m.get('ai_key_openai') if is_openai(model) else m.get('ai_key')) or '')


def _need(key, model):
    if is_openai(model):
        if not KEYS.get('openai'):
            raise RuntimeError('No OpenAI key — add it in Settings → AI features (this task uses %s)' % model)
    elif not (key or KEYS.get('anthropic')):
        raise RuntimeError('No AI key — add it in Settings → AI features')


def _usage(model, tin, tout, secs=0):
    if USAGE_SINK:
        try:
            USAGE_SINK(getattr(CTX, 'task', '') or 'other', model, int(tin or 0), int(tout or 0), float(secs or 0))
        except Exception:
            pass


def ai_call(key, model, content, max_tokens=2000, system=None):
    model = model or DEFAULT_MODEL
    _need(key, model)
    body = {'model': model, 'max_tokens': max_tokens, 'messages': [{'role': 'user', 'content': content}]}
    if system:
        body['system'] = system
    res = _post(body, key)
    return ''.join(b.get('text', '') for b in res.get('content', []) if b.get('type') == 'text')


def _line_error(e, what):
    """a request that broke on the way: a sentence the doctor understands instead of the program's own words"""
    if isinstance(e, (TimeoutError, socket.timeout)) or 'timed out' in str(e):
        return RuntimeError('%s took too long to answer (slow internet) — try again' % what)
    return RuntimeError('The connection to %s was cut — try again (%s)' % (what[0].lower() + what[1:], e))


def _http_json(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), method='POST', headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode('utf-8')).get('error', {})
            msg = err.get('message') if isinstance(err, dict) else str(err)
        except Exception:
            msg = None
        raise RuntimeError('AI service error %s: %s' % (e.code, msg or e.reason))
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise _line_error(e.reason, 'The AI service')
        raise RuntimeError('No internet connection to the AI service (%s)' % e.reason)
    except (OSError, http.client.HTTPException, ValueError) as e:          # cut while the answer was coming
        raise _line_error(e, 'The AI service')


def _post(body, key):
    """one request in Claude's form; a GPT model is asked through OpenAI and its answer given back in Claude's form"""
    if is_openai(body.get('model')):
        return _openai(body)
    res = _http_json(API_URL, body, {'x-api-key': key or KEYS.get('anthropic', ''), 'anthropic-version': '2023-06-01',
                                     'content-type': 'application/json'}, 180)
    u = res.get('usage') or {}
    _usage(body.get('model'), u.get('input_tokens'), u.get('output_tokens'))
    return res


def _oa_part(b):      # (Chat Completions form — kept for reference)
    if isinstance(b, str):
        return {'type': 'text', 'text': b}
    t = b.get('type')
    if t == 'text':
        return {'type': 'text', 'text': b.get('text', '')}
    src = b.get('source') or {}
    if t == 'image':
        return {'type': 'image_url', 'image_url': {'url': 'data:%s;base64,%s' % (src.get('media_type', 'image/jpeg'), src.get('data', ''))}}
    if t == 'document':
        return {'type': 'file', 'file': {'filename': 'document.pdf', 'file_data': 'data:application/pdf;base64,' + src.get('data', '')}}
    return {'type': 'text', 'text': str(b.get('text', ''))}


def _rs_part(b):
    """a Claude content block → the Responses API's input part"""
    if isinstance(b, str):
        return {'type': 'input_text', 'text': b}
    t = b.get('type')
    src = b.get('source') or {}
    if t == 'image':
        return {'type': 'input_image', 'image_url': 'data:%s;base64,%s' % (src.get('media_type', 'image/jpeg'), src.get('data', ''))}
    if t == 'document':
        return {'type': 'input_file', 'filename': 'document.pdf', 'file_data': 'data:application/pdf;base64,' + src.get('data', '')}
    return {'type': 'input_text', 'text': str(b.get('text', ''))}


def _openai(body):
    """OpenAI through its Responses API (the one its newer models support fully, tools included); Claude's form in and out"""
    inp = []
    for m in body.get('messages', []):
        c = m.get('content')
        role = m.get('role', 'user')
        if role == 'assistant':
            txt = c if isinstance(c, str) else ''.join(x.get('text', '') for x in c if isinstance(x, dict))
            inp.append({'role': 'assistant', 'content': [{'type': 'output_text', 'text': txt}]})
        else:
            parts = [_rs_part(x) for x in c] if isinstance(c, list) else [{'type': 'input_text', 'text': str(c)}]
            inp.append({'role': 'user', 'content': parts})
    # reasoning models spend part of the answer's room on thinking: give them more, and ask for little thinking
    ob = {'model': body['model'], 'input': inp, 'max_output_tokens': max(int(body.get('max_tokens', 2000)) * 2, 4000), 'store': False}
    if body.get('system'):
        ob['instructions'] = body['system']
    if str(body['model']).startswith(('gpt-5', 'gpt-6', 'gpt-7', 'o')):
        ob['reasoning'] = {'effort': 'low'}
    if body.get('tools'):
        ob['tools'] = [{'type': 'function', 'name': t['name'], 'description': t.get('description', ''),
                        'parameters': t.get('input_schema', {})} for t in body['tools']]
        tc = body.get('tool_choice') or {}
        ob['tool_choice'] = {'type': 'function', 'name': tc['name']} if tc.get('type') == 'tool' else 'auto'
    hdr = {'Authorization': 'Bearer ' + KEYS.get('openai', ''), 'content-type': 'application/json'}
    try:
        res = _http_json(OPENAI_URL + '/responses', ob, hdr, 240)
    except RuntimeError as e:
        if 'reasoning' not in str(e):
            raise
        ob.pop('reasoning', None)                # a model that takes no reasoning setting: once more without it
        res = _http_json(OPENAI_URL + '/responses', ob, hdr, 240)
    content = []
    for it in res.get('output') or []:
        if it.get('type') == 'message':
            txt = ''.join(x.get('text', '') for x in it.get('content') or [] if x.get('type') in ('output_text', 'text'))
            if txt:
                content.append({'type': 'text', 'text': txt})
        elif it.get('type') == 'function_call':
            try:
                content.append({'type': 'tool_use', 'name': it.get('name'), 'input': json.loads(it.get('arguments') or '{}')})
            except Exception:
                content.append({'type': 'text', 'text': it.get('arguments', '')})
    u = res.get('usage') or {}
    _usage(body['model'], u.get('input_tokens'), u.get('output_tokens'))
    inc = (res.get('incomplete_details') or {}).get('reason')
    if not content and inc:
        raise RuntimeError('OpenAI stopped before answering (%s) — try again, or choose a Claude model for this task' % inc)
    return {'content': content, 'stop_reason': 'max_tokens' if inc == 'max_output_tokens' else res.get('status')}


def ai_stt(model, audio, mime, secs=0, prompt=''):
    """speech → text (OpenAI). audio: bytes of one piece of the recording (webm/ogg/mp4/wav)"""
    if not KEYS.get('openai'):
        raise RuntimeError('No OpenAI key — add it in Settings → AI features (needed for listening to the visit)')
    import uuid
    ext = {'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'mp4', 'audio/mpeg': 'mp3', 'audio/wav': 'wav'}.get((mime or '').split(';')[0], 'webm')
    bd = 'fy' + uuid.uuid4().hex
    parts = []
    for k, v in (('model', model or 'gpt-4o-mini-transcribe'), ('prompt', prompt[:800]), ('response_format', 'json')):
        if v:
            parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (bd, k, v)).encode('utf-8'))
    parts.append(('--%s\r\nContent-Disposition: form-data; name="file"; filename="piece.%s"\r\nContent-Type: %s\r\n\r\n'
                  % (bd, ext, (mime or 'audio/webm').split(';')[0])).encode('utf-8') + audio + b'\r\n')
    parts.append(('--%s--\r\n' % bd).encode('utf-8'))
    req = urllib.request.Request(OPENAI_URL + '/audio/transcriptions', data=b''.join(parts), method='POST',
                                 headers={'Authorization': 'Bearer ' + KEYS['openai'], 'Content-Type': 'multipart/form-data; boundary=' + bd})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode('utf-8')).get('error', {}).get('message')
        except Exception:
            msg = None
        raise RuntimeError('Speech service error %s: %s' % (e.code, msg or e.reason))
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise _line_error(e.reason, 'The speech service')
        raise RuntimeError('No internet connection to the speech service (%s)' % e.reason)
    except (OSError, http.client.HTTPException, ValueError) as e:
        raise _line_error(e, 'The speech service')
    _usage(model or 'gpt-4o-mini-transcribe', 0, 0, secs)
    return (res.get('text') or '').strip()


NO_FORCED_TOOL = set()     # models that refused tool_choice "tool" (asked with "auto" from then on)


def ai_tool(key, model, content, schema, max_tokens=4000, system=None):
    """ask for an answer in a fixed structure (tool use): it comes back already parsed, so no JSON text can be malformed.
    Models that cannot be forced to use a tool get tool_choice "auto" + an instruction; a text answer is still read as JSON."""
    _need(key, model or DEFAULT_MODEL)
    body = {'model': model or DEFAULT_MODEL, 'max_tokens': max_tokens, 'messages': [{'role': 'user', 'content': content}],
            'tools': [{'name': 'answer', 'description': 'Give the complete answer in this structure. Always use this tool to answer.', 'input_schema': schema}],
            'tool_choice': {'type': 'tool', 'name': 'answer'}}
    if system:
        body['system'] = system
    try:
        if body['model'] in NO_FORCED_TOOL:
            raise RuntimeError('tool_choice')
        res = _post(body, key)
    except RuntimeError as e:
        if 'tool_choice' not in str(e):
            raise
        NO_FORCED_TOOL.add(body['model'])
        body['tool_choice'] = {'type': 'auto'}
        body['system'] = (system + ' ' if system else '') + 'Answer only by calling the "answer" tool once, with every field filled.'
        res = _post(body, key)
    for b in res.get('content', []):
        if b.get('type') == 'tool_use' and isinstance(b.get('input'), dict):
            return b['input']
    txt = ''.join(b.get('text', '') for b in res.get('content', []) if b.get('type') == 'text')
    if txt.strip():
        return parse_json(txt, key, model)
    if res.get('stop_reason') == 'max_tokens':
        raise RuntimeError('The AI answer was too long — try again')
    raise RuntimeError('The AI gave no answer (%s) — try again' % (res.get('stop_reason') or '?'))


def _close_json(t):
    """close a JSON text cut off at the token limit: an open string, then open [ and {"""
    stack, ins, esc = [], False, False
    for ch in t:
        if ins:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                ins = False
        elif ch == '"':
            ins = True
        elif ch in '[{':
            stack.append(ch)
        elif ch in ']}' and stack:
            stack.pop()
    t = t + ('"' if ins else '')
    t = re.sub(r',\s*$', '', t.rstrip())
    return t + ''.join(']' if c == '[' else '}' for c in reversed(stack))


def parse_json(txt, key=None, model=None):
    """the JSON object in an AI answer — tolerant of trailing commas, smart quotes and a cut-off end;
    as a last resort the model is asked once to repair its own JSON"""
    i = txt.find('{')
    if i < 0:
        raise RuntimeError('The AI answer could not be read — try again')
    raw = txt[i:]
    j = raw.rfind('}')
    tries = [raw[:j + 1] if j >= 0 else raw]
    t = tries[0].replace('\u201c', '"').replace('\u201d', '"')
    t = re.sub(r',\s*([\]}])', r'\1', t)
    tries += [t, _close_json(re.sub(r',\s*([\]}])', r'\1', raw))]
    for t in tries:
        try:
            return json.loads(t)
        except ValueError as e:
            err = e
    if key:
        fixed = ai_call(key, model, 'The following JSON is invalid (%s). Return the same content as valid JSON only, nothing else:\n\n%s' % (err, raw[:12000]), 4000)
        k = fixed.find('{')
        if k >= 0:
            try:
                return json.loads(fixed[k:fixed.rfind('}') + 1])
            except ValueError:
                pass
    raise RuntimeError('The AI answer could not be read — try again')


def ai_read_labs(key, model, data, mime, tests, extra=''):
    codes = '\n'.join('%s = %s (%s)' % (t['code'], t['name'], t['unit'] or '') for t in tests)
    block = ({'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': base64.b64encode(data).decode()}}
             if mime == 'application/pdf' else
             {'type': 'image', 'source': {'type': 'base64', 'media_type': mime if mime in ('image/jpeg', 'image/png', 'image/gif', 'image/webp') else 'image/jpeg',
                                           'data': base64.b64encode(data).decode()}})
    prompt = ('This is a laboratory report from Iraq. Extract every result that matches one of these test codes:\n' + codes +
              '\n\nConvert to the unit shown when the report uses another unit (e.g. creatinine µmol/L ÷ 88.4 → mg/dL, glucose mmol/L × 18 → mg/dL, '
              'cholesterol mmol/L × 38.67, TG mmol/L × 88.57, urea mmol/L × 6.006, Hb g/L ÷ 10). '
              + 'DATE: the date the sample was taken or the study was performed, as written on the sheet (collection / examination / report date — not a printing date or the date of birth). Iraqi sheets write the day first: 05/03/2026 is 2026-03-05. Give it as YYYY-MM-DD, or null if no date is written. ' +
              'Give the answer with the answer tool: {"date":"YYYY-MM-DD or null","items":[{"code":"CODE","value":number,"as_written":"text on the sheet"}],'
              '"other":["results that have no code, as written"]}') + doctor_says(extra)
    schema = {'type': 'object', 'properties': {
        'date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD or null'},
        'items': {'type': 'array', 'items': {'type': 'object', 'properties': {'code': {'type': 'string'}, 'value': {'type': 'number'}, 'as_written': {'type': 'string'}},
                                             'required': ['code', 'value']}},
        'other': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['items']}
    out = ai_tool(key, model, [block, {'type': 'text', 'text': prompt}], schema, 3000)
    valid = {t['code'] for t in tests}
    out['items'] = [i for i in out.get('items', []) if i.get('code') in valid and isinstance(i.get('value'), (int, float))]
    return out


def ai_read_sheet(key, model, data, mime, tests, extra=''):
    """any sheet a patient brings: the AI says what it is, and reads the numbers of a laboratory sheet and the text of a report"""
    codes = '\n'.join('%s = %s (%s)' % (t['code'], t['name'], t['unit'] or '') for t in tests)
    block = ({'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': base64.b64encode(data).decode()}}
             if mime == 'application/pdf' else
             {'type': 'image', 'source': {'type': 'base64', 'media_type': mime if mime in ('image/jpeg', 'image/png', 'image/gif', 'image/webp') else 'image/jpeg',
                                           'data': base64.b64encode(data).decode()}})
    prompt = ('This is a paper from a patient in Iraq. Say what it is in "type": lab (laboratory results), report (imaging such as X-ray, ultrasound, CT, MRI, '
              'echo, endoscopy, or a pathology / biopsy report), both, or other (a prescription, an identity card, a film without text, anything else). '
              'Copy only what is written; never guess a value that cannot be read — leave it out and name it in "unclear".\n\n'
              'LABORATORY: every result that matches one of these test codes goes in "labs":\n' + codes +
              '\n\nConvert to the unit shown when the sheet uses another unit (e.g. creatinine µmol/L ÷ 88.4 → mg/dL, glucose mmol/L × 18 → mg/dL, '
              'cholesterol mmol/L × 38.67, TG mmol/L × 88.57, urea mmol/L × 6.006, Hb g/L ÷ 10); as_written keeps the text of the sheet with its unit. '
              'A result in words (Positive, Negative, Trace …) is given as that word. Results without a code go in "other" with their name, value, unit and normal range as written.\n\n'
              'REPORT: copy the body faithfully in its own language into findings and the conclusion / impression / final diagnosis into conclusion; keep sizes, '
              'grades, percentages and sides. kind is one of: PET-CT, CT, MRI, US, Bone scan, X-ray, Mammogram, Echo, Endoscopy, Pathology, Other. '
              'title is a short name, e.g. "Abdominal ultrasound".\n\n'
              'DATE: the date the sample was taken or the study was performed, as written on the sheet (not a printing date or the date of birth). '
              'Iraqi sheets write the day first: 05/03/2026 is 2026-03-05. YYYY-MM-DD, or null if none is written. '
              'patient: the name of the patient as written on the sheet, or null. Answer with the answer tool.') + doctor_says(extra)
    text = {'type': ['string', 'null']}
    schema = {'type': 'object', 'properties': {
        'type': {'type': 'string', 'enum': ['lab', 'report', 'both', 'other']}, 'date': text, 'patient': text,
        'labs': {'type': 'array', 'items': {'type': 'object', 'properties': {'code': {'type': 'string'}, 'value': {'type': ['number', 'string']}, 'as_written': {'type': 'string'}},
                                            'required': ['code', 'value']}},
        'other': {'type': 'array', 'items': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'value': {'type': ['number', 'string']}, 'unit': text, 'range': text},
                                             'required': ['name', 'value']}},
        'kind': text, 'title': text, 'findings': text, 'conclusion': text,
        'unclear': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['type', 'labs']}
    return ai_tool(key, model, [block, {'type': 'text', 'text': prompt}], schema, 6000)


def ai_read_report(key, model, data, mime, extra=''):
    """an imaging or pathology report (PET-CT, CT, MRI, US, bone scan, biopsy …): its kind, date, findings and conclusion, as written"""
    block = ({'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': base64.b64encode(data).decode()}}
             if mime == 'application/pdf' else
             {'type': 'image', 'source': {'type': 'base64', 'media_type': mime if mime in ('image/jpeg', 'image/png', 'image/gif', 'image/webp') else 'image/jpeg',
                                           'data': base64.b64encode(data).decode()}})
    prompt = ('This is a medical report from Iraq (imaging such as PET-CT, CT, MRI, ultrasound, bone scan, X-ray, or a pathology / biopsy report). '
              'Copy it faithfully in its own language (usually English), do not summarise away numbers: sizes, SUVmax, sites, grades, margins, '
              'receptor results. Put the body of the report in findings and the conclusion / impression / final diagnosis in conclusion. '
              'kind is one of: PET-CT, CT, MRI, US, Bone scan, X-ray, Mammogram, Echo, Endoscopy, Pathology, Other. '
              + 'DATE: the date the sample was taken or the study was performed, as written on the sheet (collection / examination / report date — not a printing date or the date of birth). Iraqi sheets write the day first: 05/03/2026 is 2026-03-05. Give it as YYYY-MM-DD, or null if no date is written. ' +
              'Answer with the answer tool.') + doctor_says(extra)
    schema = {'type': 'object', 'properties': {
        'kind': {'type': 'string'}, 'date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD or null'},
        'title': {'type': 'string', 'description': 'short name, e.g. "PET-CT whole body" or "Breast core biopsy"'},
        'findings': {'type': 'string'}, 'conclusion': {'type': 'string'}}, 'required': ['kind', 'findings', 'conclusion']}
    return ai_tool(key, model, [block, {'type': 'text', 'text': prompt}], schema, 4000)


# ------------------------------------------------------------------ oncology clinics: the same assistant, guideline-first
def is_onc(pdata):
    return (pdata or {}).get('_specialty') == 'oncology'


ONC_RULES = ('ONCOLOGY RULES: base every suggestion on the current NCCN and ESMO guidelines first. After each test, treatment or medicine, '
             'name the source and its level in brackets, e.g. [NCCN v2.2026, category 1] or [ESMO 2025, I-A]. If something is not in NCCN/ESMO, '
             'or is off-label, say so plainly ("not NCCN/ESMO-recommended" / "off-label") and why it is still considered. Check day-1 limits '
             '(ANC, platelets, renal and liver function) and dose with BSA / Calvert / weight as appropriate; mention dose reductions for '
             'toxicity. Prefer drugs available in Iraq. Never invent guideline versions: if unsure of the exact version, write [NCCN] or [ESMO] only.')


def onc_context(pdata):
    import json as _j
    try:
        o = _j.loads((pdata.get('patient') or {}).get('onc') or '{}') or {}
    except ValueError:
        return ''
    out = []
    dx = o.get('dx') or {}
    if dx.get('site'):
        out.append('Oncology diagnosis: %s %s; T%s N%s M%s; stage %s; ECOG %s; intent %s; biomarkers: %s' % (
            dx.get('site'), dx.get('histology') or '', dx.get('t') or 'x', dx.get('n') or 'x', dx.get('m') or 'x', dx.get('stage') or '?',
            dx.get('ecog') if dx.get('ecog') not in (None, '') else '?', dx.get('intent') or '?',
            ', '.join('%s %s' % kv for kv in (dx.get('bio') or {}).items()) or 'none recorded'))
    for r in o.get('regimens') or []:
        out.append('Regimen %s (%s) from %s, q%sd × %s: %s' % (r.get('name'), r.get('status') or 'active', r.get('start') or '?', r.get('every'), r.get('cycles'),
                   '; '.join('%s %s %s d%s' % (d.get('drug'), d.get('dose'), d.get('unit'), d.get('days')) for d in r.get('drugs') or [])))
    for x in o.get('rt') or []:
        out.append('Radiotherapy: %s %s Gy / %s fx %s' % (x.get('site'), x.get('dose'), x.get('fx'), x.get('concurrent') or ''))
    cyc = []
    for v in pdata.get('visits') or []:
        try:
            c = _j.loads(v.get('onc') or '{}') or {}
        except ValueError:
            continue
        if c.get('reg'):
            tox = ', '.join('%s G%s' % kv for kv in (c.get('tox') or {}).items())
            cyc.append('%s cycle %s %s%s%s' % (v.get('date'), c.get('no'), c.get('regName'), ' HELD' if c.get('ok') is False else '', (' — toxicity: ' + tox) if tox else ''))
    if cyc:
        out.append('Cycles given: ' + ' | '.join(cyc[:12]))
    return '\n'.join(out)


def role(pdata):
    return 'medical oncologist / radiation oncologist' if is_onc(pdata) else 'internist'



def ai_summary(key, model, pdata, prompt=None):
    return ai_call(key, model, prompt or summary_prompt(pdata), 900, system=('You are assisting an oncologist. Be factual; only use the data given.' if is_onc(pdata) else 'You are assisting an internal-medicine physician. Be factual; only use the data given.'))


def summary_prompt(pdata, extra=''):
    return patient_context(pdata) + '\n\nWrite a concise clinical summary for the treating internist before today\'s visit, in English, max 180 words: ' \
        'main problems with course and control, current treatment and recent changes, important trends in labs/BP, ' \
        'and pending items (tests due, plans not yet done). Plain text, short paragraphs, no headings, no advice to see a doctor.' + doctor_says(extra)


def doctor_says(extra):
    """the doctor's own instructions for this service (Settings → AI features); they come last and win over the defaults"""
    extra = (extra or '').strip()
    return ('\n\nINSTRUCTIONS FROM THE DOCTOR (follow them; where they differ from the instructions above, the doctor\'s win; '
            'never invent data that is not given):\n' + extra[:4000]) if extra else ''


def patient_context(pdata):
    p = pdata['patient']
    lines = ['Patient: %s, %s, age %s. Smoking: %s.' % (p.get('gender') or '?', p.get('occupation') or '', p.get('age'), p.get('smoking') or '?'),
             'Chronic: ' + (p.get('chronic') or '').replace('\n', '; '), 'Allergies: ' + (p.get('allergies') or 'none recorded').replace('\n', '; '),
             'Regular meds: ' + (p.get('long_meds') or '').replace('\n', '; ')]
    for v in pdata['visits'][:15][::-1]:
        parts = ['VISIT %s' % v['date']]
        for k, lab in (('complaint', 'S'), ('exam', 'O'), ('diagnosis', 'A'), ('plan', 'P'), ('imaging', 'Imaging')):
            if v.get(k):
                parts.append('%s: %s' % (lab, v[k].replace('\n', '; ')[:700]))
        if v.get('bp_sys'):
            parts.append('BP %s/%s' % (v['bp_sys'], v.get('bp_dia')))
        if v.get('meds'):
            parts.append('Rx: ' + '; '.join(v['meds']))
        if not v.get('complaint') and v.get('notes'):
            parts.append('Notes: ' + v['notes'][:900])
        lines.append(' | '.join(parts))
    labs = {}
    for l in pdata['labs']:
        if l.get('value') is not None:
            labs.setdefault(l['code'], []).append('%s %s' % (l['date'][:7], l['value']))
    lines.append('Labs: ' + '; '.join('%s: %s' % (k, ', '.join(v[-5:])) for k, v in labs.items()))
    return '\n'.join(lines)


PLAN_MODEL = 'claude-sonnet-5-5'
PLAN_SCHEMA = {'type': 'object', 'properties': {
    'focus': {'type': 'string'}, 'red_flags': {'type': 'array', 'items': {'type': 'string'}}, 'questions': {'type': 'array', 'items': {'type': 'string'}}, 'exam': {'type': 'array', 'items': {'type': 'string'}},
    'ddx': {'type': 'array', 'items': {'type': 'object', 'properties': {'dx': {'type': 'string'}, 'for': {'type': 'string'}, 'against': {'type': 'string'}}, 'required': ['dx']}},
    'tests': {'type': 'array', 'items': {'type': 'object', 'properties': {'test': {'type': 'string'}, 'why': {'type': 'string'}}, 'required': ['test']}},
    'meds': {'type': 'array', 'items': {'type': 'object', 'properties': {'action': {'type': 'string', 'enum': ['start', 'continue', 'adjust', 'stop']},
                                                                          'line': {'type': 'string'}, 'why': {'type': 'string'}}, 'required': ['action', 'line']}},
    'plan': {'type': 'array', 'items': {'type': 'string'}}, 'follow_up_days': {'type': ['integer', 'null']}},
    'required': ['focus', 'red_flags', 'questions', 'exam', 'ddx', 'tests', 'meds', 'plan']}



def plan_context(pdata, visit, family=None):
    """the patient's file + today's entries, as text for the AI"""
    p = pdata['patient']
    L = ['PATIENT: %s, age %s, %s. Smoking: %s. Height %s cm.' % (p.get('gender') or '?', p.get('age'), p.get('occupation') or '', p.get('smoking') or '?', p.get('height') or '?'),
         'Chronic conditions: ' + (p.get('chronic') or 'none recorded').replace('\n', '; '),
         'ALLERGIES: ' + (p.get('allergies') or 'none recorded').replace('\n', '; '),
         'Regular medicines: ' + (p.get('long_meds') or 'none recorded').replace('\n', '; '),
         'Past history: ' + (p.get('past_history') or '').replace('\n', '; ')]
    if family:
        L.append('Family (linked files): ' + '; '.join('%s: %s' % (f.get('relation'), (f.get('chronic') or '').replace('\n', ', ')) for f in family if f.get('chronic')))
    reps = [f for f in pdata.get('files') or [] if f.get('conclusion') or f.get('findings')]
    if reps:      # imaging / pathology reports typed or read into the file
        L.append('IMAGING & PATHOLOGY REPORTS (newest first):')
        for f in reps[:10]:
            L.append('- %s %s %s: %s%s' % (f.get('date') or '', f.get('kind') or '', f.get('title') or '', (f.get('conclusion') or '').replace('\n', ' '),
                                          (' | Findings: ' + f['findings'].replace('\n', ' ')[:600]) if f.get('findings') else ''))
    labs = {}
    for l in sorted(pdata['labs'], key=lambda x: x['date']):
        if l.get('value') is not None:
            labs.setdefault(l['code'], []).append('%s %s' % (l['date'], l['value']))
    cr = labs.get('CREAT')
    if cr and p.get('age') and p.get('gender'):
        try:
            L.append('Latest eGFR (CKD-EPI 2021): %.0f' % egfr(float(cr[-1].split()[1]), int(p['age']), p['gender']))
        except Exception:
            pass
    L.append('LABS (date value, latest last): ' + '; '.join('%s: %s' % (k, ', '.join(v[-4:])) for k, v in labs.items()))
    prev = [v for v in pdata['visits'] if v['id'] != visit.get('id')][:6]
    for v in prev[::-1]:
        parts = ['PREVIOUS VISIT %s' % v['date']]
        for k, lab in (('complaint', 'S'), ('exam', 'O'), ('diagnosis', 'A'), ('plan', 'P'), ('imaging', 'Imaging')):
            if v.get(k):
                parts.append('%s: %s' % (lab, v[k].replace('\n', '; ')[:500]))
        if not v.get('complaint') and v.get('notes'):
            parts.append('Notes: ' + v['notes'][:600])
        if v.get('bp_sys'):
            parts.append('BP %s/%s' % (v['bp_sys'], v.get('bp_dia')))
        if v.get('meds'):
            parts.append('Rx: ' + '; '.join(v['meds']))
        L.append(' | '.join(parts))
    cur = ['TODAY (%s)' % (visit.get('date') or '')]
    for k, lab in (('bp_sys', 'BP sys'), ('bp_dia', 'BP dia'), ('hr', 'Pulse'), ('temp', 'Temp'), ('spo2', 'SpO2'), ('rbs', 'RBS'), ('weight', 'Weight kg'), ('waist', 'Waist cm')):
        if visit.get(k) not in (None, ''):
            cur.append('%s %s' % (lab, visit[k]))
    for k, lab in (('complaint', 'Complaint'), ('exam', 'Exam'), ('diagnosis', 'Diagnosis so far'), ('plan', 'Plan so far'), ('imaging', 'Imaging')):
        val = visit.get(k)
        val = val if isinstance(val, str) else ('' if val is None else json.dumps(val, ensure_ascii=False))
        if val.strip():
            cur.append('%s: %s' % (lab, val.strip().replace('\n', '; ')))
    if visit.get('meds'):
        cur.append('Medicines written today: ' + '; '.join(str(x) for x in visit['meds']))
    L.append(' | '.join(cur))
    return '\n'.join(L)


def ai_plan(key, model, pdata, visit, family=None, extra=''):
    """Suggestions for today's visit (questions, exam, differential, tests, medicines) from the history + what is typed now."""
    L = [plan_context(pdata, visit, family)]
    if is_onc(pdata):
        L += [onc_context(pdata), ONC_RULES]
    prompt = ('\n'.join(L) + '\n\n'
              'You support an experienced ' + role(pdata) + ' in Mosul, Iraq, during today\'s visit. Using the history and what is typed for today, suggest what to do NOW. '
              'Be specific to this patient (doses adjusted to eGFR, allergies and interactions respected, drugs available in Iraq by generic name). '
              'If today\'s complaint is empty, base it on follow-up of the known problems. Do not repeat things already done today. '
              'Give the answer with the answer tool, in English. Fields:\n'
              '{"focus":"one-line summary of today\'s main issue",'
              '"red_flags":["urgent warnings, or empty"],'
              '"questions":["targeted history questions to ask today"],'
              '"exam":["examination points to check today"],'
              '"ddx":[{"dx":"diagnosis","for":"supporting findings","against":"or what to check"}],'
              '"tests":[{"test":"short lab/imaging name as written on a request","why":"reason"}],'
              '"meds":[{"action":"start|continue|adjust|stop","line":"prescription line: DRUG form strength + dose/frequency","why":"reason"}],'
              '"plan":["short plan / advice items"],'
              '"follow_up_days":number or null}\n'
              'Max 6 items per list, most important first.') + doctor_says(extra)
    schema = PLAN_SCHEMA
    out = ai_tool(key, model or PLAN_MODEL, prompt, schema, 4000,
                  system=('You are a careful oncology decision-support assistant, guideline-first (NCCN / ESMO). ' if is_onc(pdata) else 'You are a careful internal-medicine decision-support assistant. ') + 'Suggestions are reviewed by the physician before use. Use only the given data; say when data is missing.')
    for k in ('red_flags', 'questions', 'exam', 'ddx', 'tests', 'meds', 'plan'):
        if not isinstance(out.get(k), list):
            out[k] = []
    return out


# ------------------------------------------------------------------ letters filled by AI (referral, medical report, echo request, lab request)
DOC_TASK = {
    'ref': ('a referral letter from the treating internist to a colleague', 'Start with a greeting to the colleague, then: who the patient is, '
            'the presenting problem, relevant background, examination / vital signs, key results, current treatment, allergies, '
            'and a clear "reason for referral" with the specific question. End with thanks. 120–220 words.'),
    'rep': ('a medical report "to whom it may concern", given at the patient\'s request', 'Factual: since when the patient is followed in the clinic, '
            'the diagnoses, the course, current medications as a numbered list, and recommendations if any. No speculation. 100–200 words.'),
    'echo': ('a request for transthoracic echocardiography', 'Brief: patient, indication (symptoms, findings, diagnoses that justify the echo), '
             'relevant background and medicines, then the specific questions for the echo doctor (e.g. LV size and EF, diastolic function, LVH, '
             'valves, pulmonary pressure, pericardium) adapted to this patient. 60–140 words.'),
}


def visit_context(visit):
    cur = ['TODAY\'S VISIT (%s)' % (visit.get('date') or '')]
    for k, lab in (('bp_sys', 'BP sys'), ('bp_dia', 'BP dia'), ('hr', 'Pulse'), ('temp', 'Temp'), ('spo2', 'SpO2'), ('rbs', 'RBS'), ('weight', 'Weight kg')):
        if visit.get(k) not in (None, ''):
            cur.append('%s %s' % (lab, visit[k]))
    for k, lab in (('complaint', 'Complaint'), ('exam', 'Exam'), ('diagnosis', 'Diagnosis'), ('plan', 'Plan'), ('imaging', 'Imaging')):
        val = visit.get(k)
        val = val if isinstance(val, str) else ('' if val is None else json.dumps(val, ensure_ascii=False))
        if val.strip():
            cur.append('%s: %s' % (lab, val.strip().replace('\n', '; ')))
    if visit.get('meds'):
        cur.append('Medicines written today: ' + '; '.join(str(x) for x in visit['meds']))
    return ' | '.join(cur)


def ai_doc(key, model, pdata, visit, kind, lang='en', to='', extra=''):
    """the text of a letter (ref / rep / echo) for the physician to edit, or the tests of a lab request (lab)"""
    p = pdata['patient']
    ctx = patient_context(pdata) + '\n' + visit_context(visit) + '\nPatient name: %s. Sex: %s.' % (p.get('name') or '', p.get('gender') or '?')
    sysm = 'You write clinical documents for an internist in Mosul, Iraq. Use only the data given; leave a clear blank "…" where something needed is missing.'
    if kind == 'lab':
        prompt = (ctx + '\n\nSuggest the laboratory tests to request today for this patient (monitoring of the known problems, today\'s complaint, '
                  'medicine safety such as renal function / potassium / LFT, and tests that are due). Short names as written on a lab request '
                  '(e.g. "CBC", "HbA1c", "S. creatinine", "Lipid profile"). Max 12, most important first. Give the answer with the answer tool.' + doctor_says(extra))
        schema = {'type': 'object', 'properties': {'tests': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'test': {'type': 'string'}, 'why': {'type': 'string'}}, 'required': ['test']}}, 'clinical_info': {'type': 'string'}}, 'required': ['tests']}
        out = ai_tool(key, model or DEFAULT_MODEL, prompt, schema, 1500, system=sysm)
        out['tests'] = [t for t in out.get('tests') or [] if isinstance(t, dict) and (t.get('test') or '').strip()][:15]
        return out
    if kind not in DOC_TASK:
        raise RuntimeError('Unknown document')
    what, how = DOC_TASK[kind]
    language = ('Arabic (formal Iraqi medical style; keep drug names, test names and diagnoses in English inside the Arabic text)'
                if lang == 'ar' else 'English')
    prompt = (ctx + '\n\nWrite %s, in %s. %s%s Do not write the clinic header, the date or the signature — they are printed by the program. '
              'Plain text only (no markdown), ready to print.' % (what, language, how, (' Addressed to: %s.' % to) if to else '')) + doctor_says(extra)
    return {'text': ai_call(key, model or DEFAULT_MODEL, prompt, 1500, system=sysm).strip()}


# ------------------------------------------------------------------ chat with the AI about this patient (doctor)
CHAT_MODEL = PLAN_MODEL


def _clean_msgs(messages):
    out = []
    for m in messages or []:
        r, c = m.get('role'), str(m.get('content') or '').strip()
        if r in ('user', 'assistant') and c:
            if out and out[-1]['role'] == r:
                out[-1]['content'] += '\n\n' + c
            else:
                out.append({'role': r, 'content': c[:8000]})
    while out and out[0]['role'] != 'user':
        out.pop(0)
    return out[-30:]


def _chat_system(pdata, visit, family, plan, extra):
    return ('You are discussing one patient with the treating ' + role(pdata) + ' in Mosul, Iraq, during today\'s visit. '
            + ((ONC_RULES + '\n' + onc_context(pdata) + '\n') if is_onc(pdata) else '') +
            'Answer in English, concise and clinical (short paragraphs or bullet points), specific to this patient: doses adjusted to renal '
            'function, allergies and interactions respected, drugs available in Iraq by generic name. Use only the data given and say '
            'when something needed is missing. The physician decides; you advise.\n\n'
            'PATIENT FILE AND TODAY\'S ENTRIES:\n' + plan_context(pdata, visit, family) +
            ('\n\nCURRENT "AI SUGGESTIONS FOR TODAY" BOX (JSON):\n' + json.dumps(plan, ensure_ascii=False)[:12000] if plan else '') +
            doctor_says(extra))


def ai_chat(key, model, pdata, visit, family, messages, plan=None, extra=''):
    _need(key, model or CHAT_MODEL)
    msgs = _clean_msgs(messages)
    if not msgs or msgs[-1]['role'] != 'user':
        raise RuntimeError('Write a message first')
    res = _post({'model': model or CHAT_MODEL, 'max_tokens': 1500, 'system': _chat_system(pdata, visit, family, plan, extra),
                 'messages': msgs}, key)
    return ''.join(b.get('text', '') for b in res.get('content', []) if b.get('type') == 'text').strip()


def ai_chat_apply(key, model, pdata, visit, family, messages, plan=None, extra=''):
    """the suggestions box, changed as agreed in the conversation"""
    msgs = _clean_msgs(messages)
    if not msgs:
        raise RuntimeError('The conversation is empty')
    talk = '\n\n'.join(('DOCTOR: ' if m['role'] == 'user' else 'AI: ') + m['content'] for m in msgs)
    prompt = ('CONVERSATION BETWEEN THE DOCTOR AND YOU ABOUT THIS PATIENT:\n' + talk + '\n\n'
              'Now give the "AI suggestions for today" box with the answer tool, changed exactly as agreed in the conversation: '
              'add what was agreed, remove or change what the doctor rejected or corrected, and keep the other items of the current box '
              'as they are (if there is no current box, build it from the conversation and the file). In English. Max 6 items per list.')
    out = ai_tool(key, model or CHAT_MODEL, prompt, PLAN_SCHEMA, 4000, system=_chat_system(pdata, visit, family, plan, extra))
    for k in ('red_flags', 'questions', 'exam', 'ddx', 'tests', 'meds', 'plan'):
        if not isinstance(out.get(k), list):
            out[k] = []
    return out


# ------------------------------------------------------------------ listening to the visit: who said what + instant findings
SCRIBE_MODEL = 'claude-haiku-5-5'
STT_MODEL = 'gpt-4o-mini-transcribe'
SCRIBE_SCHEMA = {'type': 'object', 'properties': {
    'turns': {'type': 'array', 'description': 'the whole conversation so far, split into turns, in order',
              'items': {'type': 'object', 'properties': {
                  'who': {'type': 'string', 'enum': ['doctor', 'patient', 'other']},
                  'text': {'type': 'string', 'description': 'exactly what was said (cleaned of repeated words), in its own language'}},
                  'required': ['who', 'text']}},
    'findings': {'type': 'array', 'description': 'what belongs in the visit record, each once; keep the ids of findings already given',
                 'items': {'type': 'object', 'properties': {
                     'id': {'type': 'string', 'description': 'short stable id, e.g. f1, f2 … (reuse the id of a finding you already gave)'},
                     'kind': {'type': 'string', 'enum': ['complaint', 'history', 'drug_history', 'vitals', 'exam', 'assessment',
                                                         'diagnosis', 'medicine', 'tests', 'imaging', 'advice', 'followup']},
                     'text': {'type': 'string', 'description': 'concise clinical English, as a doctor writes it in the record'},
                     'vitals': {'type': 'object', 'description': 'only for kind vitals: the numbers said',
                                'properties': {k: {'type': 'number'} for k in ('bp_sys', 'bp_dia', 'hr', 'spo2', 'rr', 'temp', 'rbs', 'weight', 'height')}},
                     'medicine': {'type': 'string', 'description': 'only for kind medicine: one prescription line, e.g. "Furosemide 40 mg tab — 1×1 morning — 1 week"'},
                     'days': {'type': 'integer', 'description': 'only for kind followup: after how many days'}},
                     'required': ['id', 'kind', 'text']}},
    'alerts': {'type': 'array', 'items': {'type': 'string'},
               'description': 'safety points the doctor should see now (interaction, dose for the kidney, allergy, red flag) — only real ones, max 3'}},
    'required': ['turns', 'findings', 'alerts']}


def ai_scribe(key, model, text, context='', given=None, prompt=None):
    """text: the raw words heard so far (no speakers). Returns turns with speakers, findings for the record, alerts"""
    model = model or SCRIBE_MODEL
    sysm = ('You listen to a consultation in an internal-medicine clinic in Mosul, Iraq (Iraqi Arabic mixed with English medical words). '
            'The transcript has no speaker labels: tell the DOCTOR (asks, examines, explains, prescribes) from the PATIENT (or a companion = other) '
            'by what is said. Then list what belongs in the visit record: complaint and its duration, history of the present illness, '
            'drug history, vitals said aloud, examination findings, the doctor\'s assessment/diagnosis, medicines he prescribes, tests and '
            'imaging he orders, advice, and follow-up. Only what was actually said — never invent. Findings in concise clinical English. '
            'Keep the ids of findings already given (listed below) and do not repeat one with a new id; correct its text if later words change it. '
            'Alerts only for real safety issues given the patient file. ' + (('The doctor\'s instructions (they win): ' + prompt) if prompt else ''))
    body = ('PATIENT FILE (short):\n' + (context or '—') + '\n\nFINDINGS ALREADY GIVEN:\n' +
            (json.dumps(given or [], ensure_ascii=False)[:4000]) + '\n\nTRANSCRIPT SO FAR:\n' + text[-24000:])
    out = ai_tool(key, model, body, SCRIBE_SCHEMA, 6000, system=sysm)
    for k in ('turns', 'findings', 'alerts'):
        if not isinstance(out.get(k), list):
            out[k] = []
    return out
