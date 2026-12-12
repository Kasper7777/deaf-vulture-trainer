"""Deaf Vulture Mark II trainer: the robot in a physics simulation, a random obstacle course, and the training itself.

Three lanes side by side: the course (in the middle), plain flat floor (to the right), and, when there are real-robot
days to train on, a lane of the step heights he met (to the left).
Skills are files of plain numbers (numpy .npz, read without pickle). Nothing in a skill file can run as a program.
Design by Safa Tharib."""
import json, math, os
for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[k] = '1'
import numpy as np
import mujoco

HERE = os.path.dirname(os.path.abspath(__file__)); UPD = os.path.join(HERE, '..', 'updates'); G = {}
TILE, ROWS = 0.16, 18                     # course: rows of tiles two abreast, each 16 cm long
LANE = {'course': 0., 'flat': 1.2, 'steps': -1.2}          # where each lane runs (x, m); he walks along -y
SKILLS = ('walk', 'run', 'hop', 'stairs', 'rough')
WALK_SPEEDS = [.20, .25, .30, .30]


def load(f):
    z = np.load(f, allow_pickle=False); d = {k: z[k] for k in z.files}; d['g'] = json.loads(str(d['g'])); d['names'] = [str(x) for x in d['names']]; return d


def save(f, d):
    t = f + '.tmp.npz'; np.savez(t, **{k: (json.dumps(v) if k == 'g' else np.array(v)) for k, v in d.items()}); os.replace(t, f)


def box(x, y, h, q=(1., 0., 0., 0.)):
    return ('<geom type="box" size="0.15 %g 0.1" pos="%g %g %g" quat="%g %g %g %g" contype="1" conaffinity="0" condim="3" friction="0.8 0.005 0.0001" priority="1" solref="0.012 1"/>'
            % (TILE / 2, x, y, h - 0.1, *q))


def course(sc):
    """the random course as extra solid boxes ahead of the start. Tiles: bumps, tilted tiles and a slope. Stairs: a flight of
    steps up, each two rows (32 cm) deep. And the steps lane: the step heights met by the real robot, each as a block he steps up onto and down off"""
    out, r = [], np.random.default_rng(sc['seed'])
    if sc.get('kind') == 'stairs':
        lev, hs = 0., r.uniform(*sc['step'], ROWS)
        for i in range(ROWS):
            if i >= 2 and i % 2 == 0:
                lev += float(hs[i])
            for c in (-1, 1):
                out.append(box(c * 0.15, -(0.25 + (i + .5) * TILE), lev if i >= 2 else 0.))
    else:
        for i in range(ROWS):
            for c in (-1, 1):
                h = 0.0 if i < 2 else float(r.uniform(0, sc['bump']) + (i - 2) * TILE * math.tan(math.radians(sc['slope'])))
                t = np.radians(r.uniform(-sc['tilt'], sc['tilt'], 2)) if i >= 2 else (0., 0.)
                q = np.zeros(4); mujoco.mju_euler2Quat(q, np.array([t[0], t[1], 0.]), 'xyz')
                out.append(box(c * 0.15, -(0.25 + (i + .5) * TILE), h, q))
    S = sc.get('steps') or []
    for i in range(ROWS if S else 0):
        h = float(S[(i // 4) % len(S)]) if i >= 2 and (i - 2) % 4 < 2 else 0.          # two rows up on a block, two rows down again
        for c in (-1, 1):
            out.append(box(LANE['steps'] + c * 0.15, -(0.25 + (i + .5) * TILE), h))
    return ''.join(out)


def start(sc=None):
    """one process: the robot (updates/body.json) on the scenario's course"""
    B = json.load(open(os.path.join(UPD, 'body.json'))); x = B['xml']
    if sc:
        x = x.replace('class="limb" type="capsule" size="0.007"', 'class="limb" conaffinity="1" condim="3" type="capsule" size="0.007"')       # the whole toe touches an edge
        x = x.replace('</worldbody>', course(sc) + '</worldbody>')
    m = mujoco.MjModel.from_xml_string(x); G.update(sc=sc, m=m, d=mujoco.MjData(m), mass=m.body_mass.copy(), arm=m.dof_armature.copy(), sole=[i for i in range(m.ngeom) if (m.geom(i).name or '').startswith('sole_')], **{k: np.array(v) for k, v in B.items() if k != 'xml'})


def scenario(seed, cores, skill='walk', vr=(.1, .45)):
    """a random course and conditions for this skill, harder on a computer that can train longer"""
    r = np.random.default_rng(seed); hard = min(1., .4 + .05 * cores)
    sc = dict(seed=int(seed), skill=skill, bump=float(r.uniform(.005, .025 * hard + .01)), tilt=float(r.uniform(1, 6 * hard)), slope=float(r.choice([0., 0., r.uniform(-5, 5) * hard])), floor=[float(r.uniform(.45, .7)), float(r.uniform(.8, 1.1))],
              servo=float(r.uniform(.82, .95)), payload=float(r.choice([0., .02, .04])), shove=float(r.uniform(.4, .4 + .4 * hard)))
    lo, hi = vr; at = lambda f: round(lo + f * (hi - lo), 3)
    if skill in ('run', 'hop'):                               # fast: milder ground, his own speeds
        sc.update(bump=sc['bump'] * .6, tilt=sc['tilt'] * .6, slope=0., speeds=[at(.2), at(.4), at(.6), at(.8)])
    elif skill == 'stairs':                                   # a flight of steps up
        sc.update(kind='stairs', step=[.018, float(.026 + .03 * hard)], speeds=[at(.3), at(.5), at(.7)])
    elif skill == 'rough':                                    # rockier
        sc.update(bump=float(r.uniform(.02, .02 + .04 * hard)), tilt=float(r.uniform(3, 3 + 8 * hard)), speeds=[at(.3), at(.5), at(.7)])
    return sc


def says(sc):
    if sc.get('kind') == 'stairs':
        g = 'steps of %.0f to %.0f mm' % (1000 * sc['step'][0], 1000 * sc['step'][1])
    else:
        g = 'bumps up to %.0f mm, tiles tilted up to %.1f deg, slope %.1f deg' % (1000 * sc['bump'], sc['tilt'], sc['slope'])
    return 'Course %d (%s): %s, floor grip %.2f to %.2f, servos down to %.0f %%, up to %.0f g in his beak, shoves up to %.2f m/s' % (
        sc['seed'], sc['skill'], g, *sc['floor'], 100 * sc['servo'], 1000 * sc['payload'], sc['shove'])


def think(N, x):
    x = np.clip((x - N['m']) / (np.sqrt(N['var']) + .01), -8, 8); n = sum(k.startswith('W') for k in N)
    for i in range(n):
        x = N['W%d' % i] @ x + N['b%d' % i]
        if i < n - 1:
            x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
    return np.clip(x, -3, 3)


def live(N, p, secs=5.0):
    """one try: -> (share of the time he stayed up, score, kept his speed and line).
    p: v speed (0 = stand), lane (course, flat or steps; flat=True is the flat lane), floor grip, servo strength, rotor, payload in the beak,
    shove (m/s), way (rad; own=True: in his own axes, as the robot logs it), when, heading (rad: a turn he is making when shoved)"""
    m, d, g, r = G['m'], G['d'], N['g'], np.random.default_rng(p['seed']); m.body_mass[:] = G['mass'] * r.uniform(.95, 1.05, m.nbody); m.geom_friction[:, 0] = p.get('floor', .8)
    m.dof_armature[6:] = np.where(G['big'] > 0, p.get('rotor', .0045), G['arm'][6:]); mujoco.mj_resetData(m, d); d.qpos[2] = .002
    d.qpos[0] = LANE['flat'] if p.get('flat') else LANE[p.get('lane', 'course')]                    # flat tries: beside the course
    d.qpos[7:] = r.uniform(-.03, .03, m.nu)
    if p.get('payload'):
        m.body_mass[m.body('head').id] = G['mass'][m.body('head').id] + p['payload']
    ts, w0, v = G['ts'] * p.get('servo', 1.), G['w0'] * p.get('servo', 1.), p['v']; still = v == 0
    f = min(1, max(0, (v - g['v'][0]) / (g['v'][1] - g['v'][0]))); T = g['T'][0] + f * (g['T'][1] - g['T'][0]); ph, act, hist, tg, sm, bad, A0 = p.get('phase', 0.), np.zeros(m.nu), None, np.zeros(m.nu), g.get('smooth', .25), 0., None
    n = int(secs * 50); at = int((1.3 + p.get('when', 0.)) * 50); R = np.zeros(9); i0 = at + 50 if p.get('shove') else 50; head = p.get('heading', 0.)
    for i in range(n):
        if i == i0:
            A0 = d.qpos[:2].copy()
        if i == at and p.get('shove'):
            way = p['way'] + (math.atan2(R[3], R[0]) if p.get('own') else 0.)
            d.qvel[0] += p['shove'] * math.cos(way); d.qvel[1] += p['shove'] * math.sin(way)
        mujoco.mju_quat2Mat(R, d.qpos[3:7]); c = 2 * math.pi * ph; yaw = math.atan2(R[3], R[0]) - (head if i >= at - 25 else 0.); q, w = d.qpos[7:], d.qvel[6:]
        yaw = (yaw + math.pi) % (2 * math.pi) - math.pi
        o = np.concatenate([d.qvel[3:6] * .25, R[6:9], [0. if still else math.sin(c), 0. if still else math.cos(c), T], q - N['q0'], w * .08, act]); hist = [o] * 3 if hist is None else hist[1:] + [o]
        act = think(N, np.concatenate(hist + [[v, 0., max(-.4, min(.4, -1.5 * yaw))]])); goal = np.clip(N['q0'] + act * N['scale'] * (G['leg'] if still else 1), G['lo'], G['hi']); ph = round(ph * 2) / 2 % 1 if still else (ph + .02 / T) % 1
        for _ in range(5):
            tg += sm * (goal - tg); q, w = d.qpos[7:], d.qvel[6:]; d.ctrl[:] = np.clip(ts * (np.clip((tg - q) / .05236, -1, 1) - w / w0), -ts, ts) - .015 * ts * np.tanh(w * 10) + G['e_lift'] - G['e_mid'] * np.sin(q + G['e_q0']); mujoco.mj_step(m, d)
        bad += (1 - R[8]) + .02 * float(np.mean((act - hist[-1][-m.nu:]) ** 2))
        if R[8] < .6 or d.subtree_com[1][2] - d.geom_xpos[G['sole'], 2].min() < .17:          # tipped over, or sunk to the floor
            return i / n, i / n - 1., False
    s = (n - i0) * .02; e, side = abs((A0[1] - d.qpos[1]) / s - v), abs(d.qpos[0] - A0[0]) / s
    if head:
        side = 0.                                                                               # a turn was asked: his line is not straight ahead
    return 1., 1. - 2 * bad / n - (2 if p.get('shove') else 10) * (max(0, e - .015) + .5 * max(0, side - .03)), e < .02 + .05 * v and side < .06


def job(a):
    N, dW, db, P = a; n = sum(k.startswith('W') for k in N) - 1
    if dW is not None:
        N = dict(N); N['W%d' % n] = N['W%d' % n] + dW; N['b%d' % n] = N['b%d' % n] + db
    return [live(N, p) for p in P]


def vary(T, k, r):
    """k tries made from real-robot situations (daypack.situations), each with small changes: size, direction, speed, floor and body.
    Servo strength is never above the published figure (1.0)"""
    out = []
    for _ in range(k):
        s = T[int(r.integers(len(T)))]; v = s['v'] * float(r.uniform(.95, 1.05)) if s['v'] else 0.
        p = dict(seed=int(r.integers(1 << 30)), v=float(np.clip(v, *s['vr'])) if v else 0., phase=float(r.choice([0., .5])), servo=float(r.uniform(.9, 1.)), rotor=float(r.choice([.0015, .0045, .0045])),
                 floor=float(r.uniform(.6, 1.)), lane='flat', real=True)
        if s['kind'] == 'shove':
            p.update(shove=s['shove'] * float(r.uniform(.8, 1.2)), when=float(r.uniform(0, .9)))                 # size +-20 %, direction +-15 deg, as dream.py on the robot
            p.update(way=float(s['way'] + r.uniform(-.26, .26)), own=True) if s.get('way') is not None else p.update(way=float(r.uniform(-math.pi, math.pi)))
            if s.get('turn'):
                p['heading'] = float(np.clip(s['turn'], -.4, .4) / 1.5 * r.uniform(.8, 1.2))
        elif s['kind'] == 'step':
            p['lane'] = 'steps'
        elif s['kind'] == 'slip':
            p['floor'] = float(s['mu'] * r.uniform(.9, 1.1)) if s.get('mu') else float(r.uniform(.2, .4))           # the log cannot tell how slippery: 0.2 to 0.4, as dream.py
        else:
            p['lane'] = 'course'
        out.append(p)
    return out


def problems(sc, k, seed):
    """k tries on this scenario's course: walking at different speeds, some shoves, weaker servos, something in the beak;
    with real-robot days, a share of them (sc['real_share']) are the real situations again"""
    r = np.random.default_rng(seed); out = []; nr = int(round(k * sc.get('real_share', 0))) if sc.get('real') else 0; sp = sc.get('speeds', WALK_SPEEDS)
    for i in range(k - nr):
        v = float(r.choice(sp))
        out.append(dict(seed=int(r.integers(1 << 30)), v=v, floor=float(r.uniform(*sc['floor'])), servo=float(r.uniform(sc['servo'], 1.)), rotor=float(r.choice([.0015, .0045, .0045])), phase=float(r.choice([0., .5])),
                        flat=bool(r.random() < sc.get('flat', 0)), payload=float(r.uniform(0, sc['payload'])), **(dict(shove=float(r.uniform(.2, sc['shove'])), way=float(r.uniform(-math.pi, math.pi)), when=float(r.uniform(0, .9))) if r.random() < .5 else {})))
    return out + (vary(sc['real'], nr, r) if nr else [])


def passed(s, p):
    """finished upright; and, unless shoved or a real-robot situation, at his speed and on his line"""
    return bool(s[0] >= 1 and (s[2] or 'shove' in p or p.get('real')))


def score(pool, N, P):
    """-> how many of the tries he finished upright, at his speed and on his line"""
    S = pool.map(job, [(N, None, None, [p]) for p in P], chunksize=2); return sum(passed(s[0], p) for s, p in zip(S, P))


def train(pool, N, sc, minutes, log=print, pairs=16, per=8, change=.25, step=.25):
    """evolution strategy on the last layer of the network: small changes, kept when they help"""
    r = np.random.default_rng(sc['seed'] + 1); n = sum(k.startswith('W') for k in N) - 1; W, b = N['W%d' % n].copy(), N['b%d' % n].copy(); W0, b0 = W.copy(), b.copy(); M = V = 0.; k = tries = 0; sg = change * np.abs(W).mean()
    import time
    t0 = time.time()
    while time.time() - t0 < minutes * 60:
        k += 1; P = problems(sc, per, int(r.integers(1 << 30))); z = [(r.normal(size=W.shape), r.normal(size=b.shape)) for _ in range(pairs)]; N['W%d' % n], N['b%d' % n] = W, b
        S = pool.map(job, [(N, s * sg * a, s * sg * c, P) for a, c in z for s in (1, -1)]); F = np.array([np.mean([q[1] for q in s]) for s in S]); tries += 2 * pairs * per
        rk = F.argsort().argsort() / (len(F) - 1) - .5; g = [sum((rk[2 * i] - rk[2 * i + 1]) * z[i][j] for i in range(pairs)) / pairs for j in (0, 1)]; g = np.concatenate([g[0].ravel(), g[1]]) - .004 * np.concatenate([(W - W0).ravel(), b - b0]) / sg
        M, V = .9 * M + .1 * g, .99 * V + .01 * g * g; s = step * sg * (M / (1 - .9 ** k)) / (np.sqrt(V / (1 - .99 ** k)) + 1e-8); W = W + s[:W.size].reshape(W.shape); b = b + s[W.size:]
        if k % 5 == 0:
            log('  %4.0f min  %6d tries  stayed up in %2.0f %%' % ((time.time() - t0) / 60, tries, 100 * np.mean([q[0] >= 1 for s in S for q in s])))
    N['W%d' % n], N['b%d' % n] = W, b; return N, tries
