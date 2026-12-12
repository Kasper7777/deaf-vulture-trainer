"""Deaf Vulture Mark II trainer: the robot in a physics simulation, a random obstacle course, and the training itself.

Skills are files of plain numbers (numpy .npz, read without pickle). Nothing in a skill file can run as a program.
Design by Safa Tharib."""
import json, math, os
for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[k] = '1'
import numpy as np
import mujoco

HERE = os.path.dirname(os.path.abspath(__file__)); UPD = os.path.join(HERE, '..', 'updates'); G = {}
TILE, ROWS = 0.16, 18                     # course: rows of tiles two abreast, each 16 cm long


def load(f):
    z = np.load(f, allow_pickle=False); d = {k: z[k] for k in z.files}; d['g'] = json.loads(str(d['g'])); d['names'] = [str(x) for x in d['names']]; return d


def save(f, d):
    t = f + '.tmp.npz'; np.savez(t, **{k: (json.dumps(v) if k == 'g' else np.array(v)) for k, v in d.items()}); os.replace(t, f)


def course(sc):
    """the random course as extra solid boxes ahead of the start; the robot walks along -y"""
    out, r = [], np.random.default_rng(sc['seed'])
    for i in range(ROWS):
        for c in (-1, 1):
            h = 0.0 if i < 2 else float(r.uniform(0, sc['bump']) + (i - 2) * TILE * math.tan(math.radians(sc['slope'])))
            t = np.radians(r.uniform(-sc['tilt'], sc['tilt'], 2)) if i >= 2 else (0., 0.)
            q = np.zeros(4); mujoco.mju_euler2Quat(q, np.array([t[0], t[1], 0.]), 'xyz')
            out.append('<geom type="box" size="0.15 %g 0.1" pos="%g %g %g" quat="%g %g %g %g" contype="1" conaffinity="0" condim="3" friction="0.8 0.005 0.0001" priority="1" solref="0.012 1"/>'
                       % (TILE / 2, c * 0.15, -(0.25 + (i + .5) * TILE), h - 0.1, *q))
    return ''.join(out)


def start(sc=None):
    """one process: the robot (updates/body.json) on the scenario's course"""
    B = json.load(open(os.path.join(UPD, 'body.json'))); x = B['xml']
    if sc:
        x = x.replace('class="limb" type="capsule" size="0.007"', 'class="limb" conaffinity="1" condim="3" type="capsule" size="0.007"')       # the whole toe touches an edge
        x = x.replace('</worldbody>', course(sc) + '</worldbody>')
    m = mujoco.MjModel.from_xml_string(x); G.update(sc=sc, m=m, d=mujoco.MjData(m), mass=m.body_mass.copy(), arm=m.dof_armature.copy(), sole=[i for i in range(m.ngeom) if (m.geom(i).name or '').startswith('sole_')], **{k: np.array(v) for k, v in B.items() if k != 'xml'})


def think(N, x):
    x = np.clip((x - N['m']) / (np.sqrt(N['var']) + .01), -8, 8); n = sum(k.startswith('W') for k in N)
    for i in range(n):
        x = N['W%d' % i] @ x + N['b%d' % i]
        if i < n - 1:
            x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
    return np.clip(x, -3, 3)


def live(N, p, secs=5.0):
    """one try on the course: -> (share of the time he stayed up, score, kept his speed and line)"""
    m, d, g, r = G['m'], G['d'], N['g'], np.random.default_rng(p['seed']); m.body_mass[:] = G['mass'] * r.uniform(.95, 1.05, m.nbody); m.geom_friction[:, 0] = p.get('floor', .8)
    m.dof_armature[6:] = np.where(G['big'] > 0, p.get('rotor', .0045), G['arm'][6:]); mujoco.mj_resetData(m, d); d.qpos[2] = .002; d.qpos[0] = 1.2 if p.get('flat') else 0.;          # flat tries: beside the course d.qpos[7:] = r.uniform(-.03, .03, m.nu)
    if p.get('payload'):
        m.body_mass[m.body('head').id] = G['mass'][m.body('head').id] + p['payload']
    ts, w0, v = G['ts'] * p.get('servo', 1.), G['w0'] * p.get('servo', 1.), p['v']; still = v == 0
    f = min(1, max(0, (v - g['v'][0]) / (g['v'][1] - g['v'][0]))); T = g['T'][0] + f * (g['T'][1] - g['T'][0]); ph, act, hist, tg, sm, bad, A0 = p.get('phase', 0.), np.zeros(m.nu), None, np.zeros(m.nu), g.get('smooth', .25), 0., None
    n = int(secs * 50); at = int((1.3 + p.get('when', 0.)) * 50); R = np.zeros(9); i0 = at + 50 if p.get('shove') else 50
    for i in range(n):
        if i == i0:
            A0 = d.qpos[:2].copy()
        if i == at and p.get('shove'):
            d.qvel[0] += p['shove'] * math.cos(p['way']); d.qvel[1] += p['shove'] * math.sin(p['way'])
        mujoco.mju_quat2Mat(R, d.qpos[3:7]); c = 2 * math.pi * ph; yaw = math.atan2(R[3], R[0]); q, w = d.qpos[7:], d.qvel[6:]
        o = np.concatenate([d.qvel[3:6] * .25, R[6:9], [0. if still else math.sin(c), 0. if still else math.cos(c), T], q - N['q0'], w * .08, act]); hist = [o] * 3 if hist is None else hist[1:] + [o]
        act = think(N, np.concatenate(hist + [[v, 0., max(-.4, min(.4, -1.5 * yaw))]])); goal = np.clip(N['q0'] + act * N['scale'] * (G['leg'] if still else 1), G['lo'], G['hi']); ph = round(ph * 2) / 2 % 1 if still else (ph + .02 / T) % 1
        for _ in range(5):
            tg += sm * (goal - tg); q, w = d.qpos[7:], d.qvel[6:]; d.ctrl[:] = np.clip(ts * (np.clip((tg - q) / .05236, -1, 1) - w / w0), -ts, ts) - .015 * ts * np.tanh(w * 10) + G['e_lift'] - G['e_mid'] * np.sin(q + G['e_q0']); mujoco.mj_step(m, d)
        bad += (1 - R[8]) + .02 * float(np.mean((act - hist[-1][-m.nu:]) ** 2))
        if R[8] < .6 or d.subtree_com[1][2] - d.geom_xpos[G['sole'], 2].min() < .17:          # tipped over, or sunk to the floor
            return i / n, i / n - 1., False
    s = (n - i0) * .02; e, side = abs((A0[1] - d.qpos[1]) / s - v), abs(d.qpos[0] - A0[0]) / s
    return 1., 1. - 2 * bad / n - (2 if p.get('shove') else 10) * (max(0, e - .015) + .5 * max(0, side - .03)), e < .02 + .05 * v and side < .06


def job(a):
    N, dW, db, P = a; n = sum(k.startswith('W') for k in N) - 1
    if dW is not None:
        N = dict(N); N['W%d' % n] = N['W%d' % n] + dW; N['b%d' % n] = N['b%d' % n] + db
    return [live(N, p) for p in P]


def problems(sc, k, seed):
    """k tries on this scenario's course: walking at different speeds, some shoves, weaker servos, something in the beak"""
    r = np.random.default_rng(seed); out = []
    for i in range(k):
        v = float(r.choice([.20, .25, .30, .30]))
        out.append(dict(seed=int(r.integers(1 << 30)), v=v, floor=float(r.uniform(*sc['floor'])), servo=float(r.uniform(sc['servo'], 1.02)), rotor=float(r.choice([.0015, .0045, .0045])), phase=float(r.choice([0., .5])),
                        flat=bool(r.random() < sc.get('flat', 0)), payload=float(r.uniform(0, sc['payload'])), **(dict(shove=float(r.uniform(.2, sc['shove'])), way=float(r.uniform(-math.pi, math.pi)), when=float(r.uniform(0, .9))) if r.random() < .5 else {})))
    return out


def score(pool, N, P):
    """-> how many of the tries he finished upright, at his speed and on his line"""
    S = pool.map(job, [(N, None, None, [p]) for p in P], chunksize=2); return sum(bool(s[0][0] >= 1 and (s[0][2] or 'shove' in p)) for s, p in zip(S, P))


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
