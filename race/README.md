# The race

Twelve everyday tasks for agents that use your computer, to compare [Squawl](https://squawl.ai) with others on the
same machine. These rules were written, and published, before any of them ran.

## Rules

- **Same words.** Each agent gets the task's text exactly as written in [`tasks.py`](tasks.py), typed, and nothing else.
- **Same start.** The script makes a fresh `Race` folder on the desktop, opens what the task needs, and starts the clock
  when you hand over the task.
- **The script decides.** It checks the result twice a second. The clock stops the moment the result is right. What an
  agent says about its own work doesn't count. It also has to still be right when the agent is finished.
- **Ten minutes** per try, then it's a miss. Three tries per task.
- **Hands off.** If an agent asks for permission, allow it and press `h` in the script, which counts the help. The clock
  keeps running, because you'd be waiting too.
- **Own defaults.** Squawl runs with `--auto`. Others run the way they come, on the fastest setting their plan allows.
  Squawl also runs on its own fastest settings (`--fastest`), which cost twice as much. That's reported separately.
- **Skydive's settings.** Action speed on Fast, microphone muted, model speed as the plan allows. It doesn't say when it's
  finished, so it gets 30 seconds after the result is right, and then that result is checked again.
- **Everything is published,** misses included, with the date, versions, plan and computer.

We count, in this order: tasks solved, then the middle time of the solved tries, then how often someone had to help.

## What it can't tell you

Twelve tasks are a small sample, one computer is one computer, and we make one of the contestants. The tasks need
nothing private, so they leave out mail, calendars and real shops. Run it yourself and tell us what you get.

## Run it

```sh
python race/run.py squawl                    # all twelve, three tries each
python race/run.py squawl --only haiku --tries 1
python race/run.py skydive                   # shows you the text to hand over, and times it
python race/run.py skydive --hand-over       # opens Skydive and gives it the text itself
```

Close your own windows first: these agents send what's on the screen to the company that runs them. Only the `Race`
folder on your desktop and your light or dark setting are changed, and the setting is put back.
