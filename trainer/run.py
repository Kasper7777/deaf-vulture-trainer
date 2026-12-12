"""Deaf Vulture Mark II trainer.

    python run.py                          look at this computer, make a random course, train his walk for 30 minutes, save the result
    python run.py --skill stairs           another skill: walk, run, hop, stairs or rough
    python run.py --minutes 120            train longer
    python run.py --cores 4                use this many processor cores (default: all but one)
    python run.py --from-robot ../days     also train on days of the real robot (a day pack day_<date>_<robot>.zip, or a folder of them):
                                           half the tries are his real situations again, half the random course

The result goes in submissions/<name>/: the improved skill (skill.npz) and a report (report.json). Send it with a pull request
to this repository (see README.md). Nothing is sent by this program itself.
Design by Safa Tharib."""
import argparse, hashlib, json, os, platform, secrets, subprocess, sys, time
from multiprocessing import Pool
import numpy as np
import core, daypack

VERSION = 2
GAIN = 3                                   # a result is kept only if it finishes at least this many more tries, on each test it must be better on


def machine():
    """what is reported about this computer: no names, no addresses, no files"""
    gpu = ''
    try:
        gpu = subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'], capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
    except Exception:
        pass
    return dict(system=platform.system(), processor_cores=os.cpu_count(), graphics_card=gpu or 'none found', python=platform.python_version())


def robot_days(where, skill):
    packs, bad = [], []
    for f in [f for w in where for f in daypack.find(w)]:
        try:
            packs.append(daypack.read(f))
        except Exception as e:
            bad.append('%s: %s' % (os.path.basename(f), e))
    for b in bad:
        print('Left out, damaged or not a day pack:', b)
    if not packs:
        sys.exit('No day packs to train on in %s' % ', '.join(where))
    if skill is None:                                         # the skill he had most trouble with
        cnt = {}
        for P in packs:
            for e in P['events']:
                if e['what'] in ('shove', 'step', 'slip', 'fall'):
                    cnt[e.get('skill', 'walk')] = cnt.get(e.get('skill', 'walk'), 0) + 1
        skill = max(cnt, key=cnt.get) if cnt else 'walk'
    return packs, skill


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--minutes', type=float, default=30); ap.add_argument('--cores', type=int, default=max(1, (os.cpu_count() or 2) - 1)); ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--skill', choices=core.SKILLS, default=None, help='default: walk; with --from-robot, the skill with the most real events')
    ap.add_argument('--from-robot', nargs='+', default=[], help='day packs of the real robot, or folders of them'); ap.add_argument('--real-share', type=float, default=.5, help='share of the training tries that are real situations')
    ap.add_argument('--out', default=os.path.join(core.HERE, '..', 'submissions'))
    ap.add_argument('--save-always', action='store_true', help='save the result even when it is no better (only for trying out the whole loop: such a result does not pass review)'); A = ap.parse_args()
    packs, skill = robot_days(A.from_robot, A.skill) if A.from_robot else ([], A.skill or 'walk')
    man = json.load(open(os.path.join(core.UPD, 'manifest.json'))); key = 'skills/%s.npz' % skill; f = os.path.join(core.UPD, key)
    for k in (key, 'body.json'):
        if hashlib.sha256(open(os.path.join(core.UPD, k), 'rb').read()).hexdigest() != man['files'][k]['sha256']:
            sys.exit('updates/%s does not match updates/manifest.json: get the repository again' % k)
    N = core.load(f); vr = tuple(N['g']['v'])
    M = machine(); seed = A.seed or secrets.randbelow(1 << 30); sc = core.scenario(seed, A.cores, skill, vr)
    print('This computer:', ', '.join('%s %s' % (k.replace('_', ' '), v) for k, v in M.items()))
    print('Skill: %s (speeds %.2f to %.2f m/s)' % (skill, *vr)); print(core.says(sc))
    T, RX, used = [], [], []
    if packs:
        T, cnt = daypack.situations(packs, skill, vr)
        used = [dict(name=P['name'], sha256=P['sha256'], simulated=bool(P['manifest'].get('simulated')), events=len(P['events'])) for P in packs]
        print('Robot days: %d (%d real, %d SIMULATED), %d events; for %s: %d shoves, %d steps, %d slips, %d falls with nothing logged before them; %d made easier to the most this trainer practises'
              % (len(packs), cnt['real_days'], cnt['simulated_days'], cnt['events'], skill, cnt['shove'], cnt['step'], cnt['slip'], cnt['fall'], cnt['clipped']))
        if not T:
            sys.exit('No events of %s in these days: try --skill with one he used' % skill)
        sc.update(real=T, real_share=A.real_share, steps=daypack.step_heights(T)); RX = core.vary(T, int(min(120, max(40, 3 * len(T)))), np.random.default_rng(2027))
    exam = core.problems(dict(sc, real_share=0), 120, seed + 7); FL = core.problems(dict(sc, real_share=0, flat=1., shove=.3, payload=0, servo=.95), 60, 99)
    O = core.load(f); n = sum(k.startswith('W') for k in O) - 1
    test = lambda pool, X: (core.score(pool, X, exam), core.score(pool, X, RX) if RX else None, core.score(pool, X, FL))
    with Pool(A.cores, core.start, (sc,)) as pool:
        before, rb, f0 = test(pool, O)
        print('Before training: course %d of %d%s, flat %d of %d' % (before, len(exam), ', real situations %d of %d' % (rb, len(RX)) if RX else '', f0, len(FL)))
        t0 = time.time(); N, tries = core.train(pool, N, dict(sc, flat=.35), A.minutes)          # a third of the random tries on the flat, so that he does not lose his normal walk
        best, NT = None, N
        for share in (1., .75, .5, .3):                   # the new skill, then blends with his old one: keep the strongest that loses nothing on the flat
            X = dict(N); X['W%d' % n] = O['W%d' % n] + share * (N['W%d' % n] - O['W%d' % n]); X['b%d' % n] = O['b%d' % n] + share * (N['b%d' % n] - O['b%d' % n])
            c, rl, fl = test(pool, X); print('  %3.0f %% of the change: course %d of %d%s, flat %d of %d' % (100 * share, c, len(exam), ', real %d of %d' % (rl, len(RX)) if RX else '', fl, len(FL)))
            if fl >= f0 - 1 and (best is None or c + (rl or 0) > best[0] + (best[1] or 0)):
                best = (c, rl, fl, X, share)
        after, ra, f1, N = (best[0], best[1], best[2], best[3]) if best else (before, rb, f0, O)
    print('After training: course %d of %d%s, flat %d of %d' % (after, len(exam), ', real situations %d of %d' % (ra, len(RX)) if RX else '', f1, len(FL)))
    better = not (after < before + GAIN or (RX and ra < rb + GAIN) or f1 < f0 - 1)
    if not better:
        print('No better than before%s: nothing to send this time. Try again: every run makes a new course.' % (' on both the course and the real situations' if RX else ''))
        if not A.save_always:
            return None
        N = N if best else NT                                                     # --save-always: the best blend, or the result as trained
    name = time.strftime('%Y%m%d_%H%M%S_') + secrets.token_hex(3); out = os.path.join(A.out, name); os.makedirs(out)
    core.save(os.path.join(out, 'skill.npz'), N)
    rep = dict(trainer=VERSION, update=man['version'], skill=skill, better=bool(better), base_sha256=man['files'][key]['sha256'], course={k: v for k, v in sc.items() if k not in ('real', 'steps')}, machine=M, minutes=round((time.time() - t0) / 60, 1), tries=tries,
               course_before=before, course_after=after, course_of=len(exam), flat_before=f0, flat_after=f1, flat_of=len(FL),
               sha256=hashlib.sha256(open(os.path.join(out, 'skill.npz'), 'rb').read()).hexdigest())
    if RX:
        rep.update(from_robot=used, real_before=rb, real_after=ra, real_of=len(RX), real_share=A.real_share, steps=sc['steps'])
    json.dump(rep, open(os.path.join(out, 'report.json'), 'w'), indent=1); print('Saved in %s. See README.md for how to send it.' % os.path.normpath(out)); return out


if __name__ == '__main__':
    main()
