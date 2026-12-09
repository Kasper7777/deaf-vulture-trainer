"""Deaf Vulture Mark II trainer.

    python run.py                    look at this computer, make a random course, train for 30 minutes, save the result
    python run.py --minutes 120      train longer
    python run.py --cores 4          use this many processor cores (default: all but one)

The result goes in submissions/<name>/: the improved walk (skill.npz) and a report (report.json). Send it with a pull request
to this repository (see README.md). Nothing is sent by this program itself.
Design by Safa Tharib."""
import argparse, hashlib, json, os, platform, secrets, shutil, subprocess, sys, time
from multiprocessing import Pool
import numpy as np
import core

VERSION = 1


def machine():
    """what is reported about this computer: no names, no addresses, no files"""
    gpu = ''
    try:
        gpu = subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'], capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
    except Exception:
        pass
    return dict(system=platform.system(), processor_cores=os.cpu_count(), graphics_card=gpu or 'none found', python=platform.python_version())


def scenario(seed, cores):
    """a random course and conditions, harder on a computer that can train longer"""
    r = np.random.default_rng(seed); hard = min(1., .4 + .05 * cores)
    return dict(seed=int(seed), bump=float(r.uniform(.005, .025 * hard + .01)), tilt=float(r.uniform(1, 6 * hard)), slope=float(r.choice([0., 0., r.uniform(-5, 5) * hard])), floor=[float(r.uniform(.45, .7)), float(r.uniform(.8, 1.1))],
                servo=float(r.uniform(.82, .95)), payload=float(r.choice([0., .02, .04])), shove=float(r.uniform(.4, .4 + .4 * hard)))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--minutes', type=float, default=30); ap.add_argument('--cores', type=int, default=max(1, (os.cpu_count() or 2) - 1)); ap.add_argument('--seed', type=int, default=0); A = ap.parse_args()
    man = json.load(open(os.path.join(core.UPD, 'manifest.json'))); f = os.path.join(core.UPD, 'skills', 'walk.npz')
    if hashlib.sha256(open(f, 'rb').read()).hexdigest() != man['files']['skills/walk.npz']['sha256']:
        sys.exit('updates/skills/walk.npz does not match updates/manifest.json: get the repository again')
    M = machine(); seed = A.seed or secrets.randbelow(1 << 30); sc = scenario(seed, A.cores)
    print('This computer:', ', '.join('%s %s' % (k.replace('_', ' '), v) for k, v in M.items()))
    print('Course %d: bumps up to %.0f mm, tiles tilted up to %.1f deg, slope %.1f deg, floor grip %.2f to %.2f, servos down to %.0f %%, up to %.0f g in his beak, shoves up to %.2f m/s'
          % (seed, 1000 * sc['bump'], sc['tilt'], sc['slope'], *sc['floor'], 100 * sc['servo'], 1000 * sc['payload'], sc['shove']))
    N = core.load(f); exam = core.problems(sc, 120, seed + 7)
    with Pool(A.cores, core.start, (sc,)) as pool:
        before = core.score(pool, N, exam); print('Before training: %d of %d tries on this course' % (before, len(exam)))
        t0 = time.time(); N, tries = core.train(pool, N, dict(sc, flat=.35), A.minutes)          # a third of the training on the flat, so that he does not lose his normal walk
        O, FL = core.load(f), core.problems(dict(sc, flat=1., shove=.3, payload=0, servo=.95), 60, 99); f0 = core.score(pool, O, FL); n = sum(k.startswith('W') for k in O) - 1; best = None
        for share in (1., .75, .5, .3):                   # the new walk, then blends with his old one: keep the strongest that loses nothing on the flat
            X = dict(N); X['W%d' % n] = O['W%d' % n] + share * (N['W%d' % n] - O['W%d' % n]); X['b%d' % n] = O['b%d' % n] + share * (N['b%d' % n] - O['b%d' % n])
            c, fl = core.score(pool, X, exam), core.score(pool, X, FL); print('  %3.0f %% of the change: course %d of %d, flat %d of 60' % (100 * share, c, len(exam), fl))
            if fl >= f0 - 1 and (best is None or c > best[0]):
                best = (c, fl, X, share)
        after, flat, N = (best[0], [f0, best[1]], best[2]) if best else (before, [f0, f0], O); print('After training: %d of %d tries on this course' % (after, len(exam)))
    print('On the flat: %d before, %d after (of 60)' % tuple(flat))
    if after <= before + 2 or flat[1] < flat[0] - 1:
        print('No better than before: nothing to send this time. Try again: every run makes a new course.'); return
    name = time.strftime('%Y%m%d_%H%M%S_') + secrets.token_hex(3); out = os.path.join(core.HERE, '..', 'submissions', name); os.makedirs(out)
    core.save(os.path.join(out, 'skill.npz'), N)
    rep = dict(trainer=VERSION, update=man['version'], skill='walk', course=sc, machine=M, minutes=round((time.time() - t0) / 60, 1), tries=tries, course_before=before, course_after=after, course_of=len(exam), flat_before=flat[0], flat_after=flat[1],
               sha256=hashlib.sha256(open(os.path.join(out, 'skill.npz'), 'rb').read()).hexdigest())
    json.dump(rep, open(os.path.join(out, 'report.json'), 'w'), indent=1); print('Saved in submissions/%s. See README.md for how to send it.' % name)


if __name__ == '__main__':
    main()
