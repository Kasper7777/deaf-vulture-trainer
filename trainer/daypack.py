"""Deaf Vulture Mark II trainer: reads a day of the real robot (a day pack, day_<date>_<robot>.zip) and turns its events into training situations.

A day pack is made on the robot by export_day.py. It holds numbers only: the day's events (shoves, stumbles at steps, slips, falls,
get-ups, how each skill went), battery and temperature summaries, the skill versions he used, and the dream reports. The format of the
events is in the pack itself (events_schema.json). Every file in it is checked against the sha256 in its manifest before it is used,
and nothing is unpacked to disk.
Design by Safa Tharib."""
import glob, hashlib, json, math, os, re, zipfile

KIND, FORMAT, MAX_BYTES = 'deaf-vulture-day', 1, 50 * 2 ** 20
FILES = ('manifest.json', 'events.jsonl', 'health.json', 'skills.json', 'dreams.jsonl', 'events_schema.json')
MAX_SHOVE, MAX_STEP = 1.0, 0.08            # practised at most this hard (m/s, m): beyond it nothing can be learnt on this body


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def clean(row, S):
    """keeps only numbers, true/false and declared single words, under the names the schema uses -> row or None"""
    if not isinstance(row, dict):
        return None
    word, fa, ea = re.compile(S['word']), {a: k for k, v in S.get('field_aliases', {}).items() for a in v}, {a: k for k, v in S.get('event_aliases', {}).items() for a in v}
    what = ea.get(row.get('what'), row.get('what'))
    if not isinstance(what, str) or not word.match(what):
        return None
    decl = dict(S['common'], **S['events'].get(what, {}).get('fields', {})); out = {'what': what}
    for k, v in row.items():
        k = fa.get(k, k); d = decl.get(k, {})
        if k == 'what':
            continue
        if isinstance(v, bool) or _num(v):
            out[k] = v
        elif isinstance(v, list) and 0 < len(v) <= 32 and all(_num(x) for x in v):
            out[k] = v
        elif isinstance(v, str) and k == 'at':
            out[k] = v
        elif isinstance(v, str) and d.get('type') == 'word':
            v = v.strip().lower().replace(' ', '_')
            if word.match(v) and v in d.get('values', [v]):
                out[k] = v
    return out


def read(path):
    """-> dict(manifest, events, health, skills, dreams, schema, sha256, name). Raises ValueError if the pack is damaged or not a day pack"""
    raw_zip = open(path, 'rb').read()
    if len(raw_zip) > MAX_BYTES:
        raise ValueError('too big')
    import io
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as z:
        extra = [n for n in z.namelist() if n not in FILES]
        if extra:
            raise ValueError('files that do not belong in a day pack: ' + ', '.join(extra))
        if sum(i.file_size for i in z.infolist()) > MAX_BYTES:
            raise ValueError('too big unpacked')
        raw = {n: z.read(n) for n in z.namelist()}
    if 'manifest.json' not in raw:
        raise ValueError('no manifest.json')
    man = json.loads(raw['manifest.json'])
    if man.get('kind') != KIND or not isinstance(man.get('format'), int) or man['format'] > FORMAT:
        raise ValueError('not a day pack this trainer can read: get the latest trainer')
    for n, i in man.get('files', {}).items():
        if n not in raw or hashlib.sha256(raw[n]).hexdigest() != i.get('sha256'):
            raise ValueError('%s is missing or does not match its checksum' % n)
    for n in raw:
        if n != 'manifest.json' and n not in man.get('files', {}):
            raise ValueError('%s is not in the manifest' % n)
    S = json.loads(raw['events_schema.json']); ev = [clean(json.loads(l), S) for l in raw['events.jsonl'].decode().splitlines() if l.strip()]
    return dict(manifest=man, schema=S, events=[e for e in ev if e], health=json.loads(raw.get('health.json') or b'{}'), skills=json.loads(raw.get('skills.json') or b'{}'),
                dreams=[json.loads(l) for l in (raw.get('dreams.jsonl') or b'').decode().splitlines() if l.strip()], sha256=hashlib.sha256(raw_zip).hexdigest(), name=os.path.basename(path))


def find(where):
    """a day pack, or a folder of them -> list of paths"""
    if os.path.isdir(where):
        return sorted(glob.glob(os.path.join(where, 'day_*.zip')))
    return [where]


def situations(packs, skill, vr):
    """the real events of this skill as situations to practise -> (situations, summary). vr: the skill's speed range (m/s).
    shove    his speed and turn, the shove's size (corrected for the detector) and its direction in his own axes
    step     a step of the height he met (one he did not get onto), on the steps lane
    slip     a floor as slippery as the one he slipped on (or 0.3 to 0.5 if not known)
    fall     with a slip just before: practised as a slip; with a shove or step: that event's own row is practised;
             with nothing logged before it: on the course at his speed if he was moving; not practised if he was standing or getting up
    get-ups, skill outcomes and health rows are counted but not practised (the trainer has no get-up)"""
    out, n = [], dict(events=0, shove=0, step=0, slip=0, fall=0, fall_explained=0, not_practised=0, other_skills=0, clipped=0, simulated_days=0, real_days=0)
    mid = vr[0] + .5 * (vr[1] - vr[0])
    for P in packs:
        n['simulated_days' if P['manifest'].get('simulated') else 'real_days'] += 1
        reads = float(P['schema'].get('detector', {}).get('shove_reads', .82))
        for e in P['events']:
            n['events'] += 1
            if e.get('skill', 'walk') != skill:
                n['other_skills'] += 1
                continue
            w, v = e['what'], float(e['v']) if _num(e.get('v')) else mid
            walking = lambda: min(max(v, vr[0]), vr[1]) if v > 0 else mid
            s = None
            if w == 'shove' and _num(e.get('shove')):
                sz = e['shove'] / reads; n['clipped'] += sz > MAX_SHOVE
                s = dict(kind='shove', shove=min(sz, MAX_SHOVE), way=e.get('way') if _num(e.get('way')) else None, v=min(max(v, vr[0]), vr[1]) if v > 0 else 0., turn=e.get('turn', 0.) if _num(e.get('turn')) else 0.)
            elif w == 'step' and e.get('outcome') != 'up':
                h = abs(float(e['step_m'])) if _num(e.get('step_m')) else .03; n['clipped'] += h > MAX_STEP
                s = dict(kind='step', step=min(h, MAX_STEP), v=walking())
            elif w == 'slip' or (w == 'fall' and e.get('slip') not in (None, False) and not _num(e.get('shove'))):
                s = dict(kind='slip', mu=e['mu'] if _num(e.get('mu')) and .05 < e['mu'] < 1.5 else None, v=walking())
            elif w == 'fall' and (_num(e.get('shove')) or _num(e.get('step_m'))):
                n['fall_explained'] += 1        # the shove or step that knocked him over is its own row: not counted twice
                continue
            elif w == 'fall' and v > 0 and not e.get('getting_up'):
                s = dict(kind='fall', v=walking())
            if s is None:
                n['not_practised'] += 1
                continue
            s['vr'] = list(vr); n[s['kind']] += 1; out.append(s)
    return out, n


def step_heights(T, most=8):
    """the step heights for the steps lane, at most `most` of them, spread over what was met"""
    h = sorted({round(s['step'], 3) for s in T if s['kind'] == 'step'})
    return [h[int(i)] for i in sorted({round(x) for x in [j * (len(h) - 1) / max(1, most - 1) for j in range(most)]})] if h else []
