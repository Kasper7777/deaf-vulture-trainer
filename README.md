# Deaf Vulture Mark II trainer

The Deaf Vulture Mark II is a two-legged walking robot in the form of a vulture. Design by Safa Tharib.

This repository lets you help him walk better. Your computer builds a random obstacle course, the robot practises on it in a physics simulation, and you send back what he learnt. Every result is checked before it reaches the robot.

The robot itself also reads this repository. The `updates` folder holds his current skills. When a new version is published, the robot checks it and examines it, then waits until a person approves it.

## What you need

- Windows, macOS or Linux
- Python 3.10 or newer
- About 1 GB of free memory for each processor core used

No graphics card is needed.

```
pip install -r trainer/requirements.txt
```

## Running it

```
cd trainer
python run.py
```

It will:

1. Look at your computer: the number of processor cores and the graphics card, if there is one.
2. Make a random course. Bumps, tilted tiles, slopes, slippery floor, weaker motors, something carried in his beak and shoves all vary. A computer with more cores gets a harder course.
3. Test his current walk on the course.
4. Train for 30 minutes. Add `--minutes 120` for longer, `--cores 4` to leave more of your computer free.
5. Test again, on the course and on flat ground. A result is kept only if he does better on the course and no worse on the flat.
6. Save the result in `submissions/<date>_<code>/`: `skill.npz`, the improved skill, and `report.json`, the numbers.

Longer runs give better results. A short run usually finds nothing worth keeping, and the program says so.

### Other skills

The walk is trained by default. The other skills in `updates/skills` can be trained the same way:

```
python run.py --skill run        faster, on milder ground
python run.py --skill hop        both feet together
python run.py --skill stairs     a flight of steps up
python run.py --skill rough      rockier ground
```

### Days of the real robot

The robot records what happens to him during a day: shoves, stumbles at steps, slips, falls and get-ups. A day is packed into one file, `day_<date>_<robot>.zip`, which holds numbers only. Days that the maintainer has chosen to share are in the `days` folder. To train on them as well:

```
python run.py --from-robot ../days
```

Half of the training tries are then his real situations again (the same shove sizes and directions, step heights, floor grip and speeds, each with small changes), and half are the random course. The result is tested on the real situations, the course and flat ground, and is kept only if he does better on the real situations and on the course, and no worse on the flat. Without `--skill`, it trains the skill he had most trouble with that day.

## Sending a result

1. Fork this repository on GitHub.
2. Add your `submissions/<date>_<code>` folder.
3. Open a pull request.

If you do not use GitHub pull requests, open an issue and attach the folder as a zip file.

New to GitHub? See "How GitHub is used here" below.

## What is sent

Only what is in the result folder: the skill file, and a report with your course, the scores, the training time, your operating system, the number of processor cores, the graphics card model and the Python version. If you trained on robot days, the report also names those days and their checksums. No names, addresses, user names or other files.

## What happens next

Each result is checked by the maintainer, on tests that are not in this repository:

- the file must contain only numbers, in the right shape, with only the last layer changed, matching its checksum;
- he must be better at what the result set out to improve, and no worse at walking and standing, at the right speed and in a straight line, on a course he has not seen;
- then he is tested in a second simulator.

A result that passes becomes part of his next update. Most results will not pass, and that is expected.

## The whole loop

```
  ROBOT          run.py records shoves, stumbles, slips, falls, get-ups (numbers only)
    |
    |  export_day.py                  -> day_<date>_<robot>.zip
    v
  USB stick, or get_day.py over the network
    |
    v
  MAINTAINER'S   days/                (stays there; share_day.py copies a day, stripped, to days/ here)
  COMPUTER         |
    |  trainer/run.py --from-robot days/        VOLUNTEERS: trainer/run.py, on random courses and the shared days
    v                                                 |
  submissions/<name>/  skill.npz + report.json  <-----+  (pull request)
    |
    |  review.py     hidden exam
    |  Webots        second simulator
    |  publish.py    -> updates/skills/*.npz, updates/manifest.json (sha256 of every file),
    |                   manifest.json.sig (signed with the maintainer's private key)
    v
  GITHUB          this repository, updates/          (commit and push)
    |
    |  update.py on the robot, while he lies down:
    |  signed by the maintainer?  a newer version?  every file matches its sha256?
    |  every changed skill passes his own exam?   -> staged, not installed
    v
  OPERATOR        update.py --approve <version>: reads what changes, types yes
    |
    v
  ROBOT          the new skill is used; the one before is kept (update.py --undo)
```

## How GitHub is used here

- **Repository.** A folder of files with its full history. There are two. The robot's design (drawings, body model, the main training programs) is in a private repository that only the maintainer can see. This one is public. It holds only what anyone may run: the trainer, the published skills and the shared robot days.
- **Fork.** Your own copy of this repository on GitHub. You can change your copy freely; this one is not touched.
- **Commit.** A saved set of changes, with a short note, in your copy's history.
- **Push.** Sends your commits from your computer to your fork on GitHub.
- **Pull request.** Asks the maintainer to take your commits into this repository. The maintainer sees exactly which files you added and can accept or decline.

**Sending a result, step by step** (in GitHub Desktop, or with `git` as shown):

1. On github.com, open this repository and press **Fork**.
2. Get your fork onto your computer: `git clone https://github.com/<your user name>/deaf-vulture-trainer`
3. Run the trainer. Your result is in `submissions/<date>_<code>/`.
4. Commit it: `git add submissions/<date>_<code>` then `git commit -m "walk, 120 minutes"`
5. Push it: `git push`
6. On github.com, open your fork and press **Contribute**, then **Open pull request**.

**What the maintainer does with it:** checks it with the review program on a hidden exam, then in a second simulator. A result that passes is published into `updates/` with its checksum, and pushed here.

**How the robot gets it:** the robot reads `updates/manifest.json` and its signature, `updates/manifest.json.sig`, from this repository. The manifest is signed by the maintainer with a private key that is never in any repository; the robot holds only the matching public key. An unsigned manifest, one signed with another key, or one changed after signing, is refused. A checksum shows that a file arrived undamaged; the signature shows who published it. If the version is newer than his, he downloads each file and compares its sha256 checksum with the signed manifest; one wrong checksum and nothing is changed. An update may contain only skills and the body model, and only skills that have an exam on the robot. He then sits his own exam for every skill the update changes. If it passes, the update is staged, not installed: a person reads a short summary of what changes and installs it with `python update.py --approve <version>`. Nothing installs by itself.

**How the robot's days come back:** the robot packs a day with `export_day.py`. The maintainer copies it off with a USB stick or `get_day.py`, and trains on it with `run.py --from-robot`. Days stay on the maintainer's computer unless they are shared here on purpose.

## The skill files and day packs

A skill is a file of plain numbers (`.npz`, read without pickle). Nothing in it can run as a program. The robot checks the signature of `updates/manifest.json`, and every file against the checksum in it, before using it.

A day pack is a zip of plain text: `events.jsonl` (one event per line), `health.json` (battery and temperature summaries), `skills.json`, `dreams.jsonl`, the event format `events_schema.json`, and `manifest.json` with the sha256 of each file. It holds no camera images, no location and no free text. The trainer checks every checksum and never unpacks a pack to disk. A shared day has no robot name, only the month, and event times only as seconds from the first event.

## Rights

The trainer's program code (the `trainer/` folder) is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License, version 3 or (at your option) any later version. See `LICENSE`.

The robot's design, body model (`updates/body.json`) and skills (`updates/skills/`) are © Safa Tharib and are not covered by that licence. You may run the trainer and send results. Please do not republish the body model or the skills elsewhere.

Design by Safa Tharib.
