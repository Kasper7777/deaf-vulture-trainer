# Deaf Vulture Mark II trainer

The Deaf Vulture Mark II is a two-legged walking robot in the form of a vulture, designed by Safa Tharib.
This repository lets you help him walk better. Your computer builds a random obstacle course, the robot practises on it in a physics simulation, and you send back what he learnt. Every result is checked before it reaches the robot.

The robot itself also reads this repository. The `updates` folder holds his current skills, and he downloads a new version when one is published.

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
6. Save the result in `submissions/<date>_<code>/`: `skill.npz`, his improved walk, and `report.json`, the numbers.

Longer runs give better results. A short run usually finds nothing worth keeping, and the program says so.

## Sending a result

1. Fork this repository on GitHub.
2. Add your `submissions/<date>_<code>` folder.
3. Open a pull request.

If you do not use GitHub pull requests, open an issue and attach the folder as a zip file.

## What is sent

Only what is in the result folder: the skill file, and a report with your course, the scores, the training time, your operating system, the number of processor cores, the graphics card model and the Python version. No names, addresses, user names or other files.

## What happens next

Each result is checked by the maintainer, on tests that are not in this repository:

- the file must contain only numbers, in the right shape, matching its checksum;
- he must be better at being shoved and no worse at walking and standing, at the right speed and in a straight line;
- then he is tested in a second simulator.

A result that passes becomes part of his next update. Most results will not pass, and that is expected.

## The skill files

A skill is a file of plain numbers (`.npz`, read without pickle). Nothing in it can run as a program. The robot checks every file against the checksum in `updates/manifest.json` before using it.

## Rights

The robot's design, body model and skills are © Safa Tharib. You may run the trainer and send results. Please do not republish the body model or the skills elsewhere.
