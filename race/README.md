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
- **Hands off.** If an agent asks for permission, allow it and press `h` in the script (Control+Option+H with `--hand-over`), which counts the help. The clock
  keeps running, because you'd be waiting too.
- **Two runs each,** reported separately: normal and fastest.

  | | Squawl | Skydive |
  |---|---|---|
  | Normal | its defaults, with `--auto` | its defaults, Action speed on Balanced |
  | Fastest | adds `--fast --pace fast`, at twice the price | Action speed on Fast |

  Skydive's faster *model* needs a $500 plan. If we don't have that, we say so next to the results.
- **Skydive gets up to 30 seconds** to finish up after the result is right, or until it has been quiet for a few seconds.
  Then the result is checked again. If something disturbs it, like a hand on the mouse, the try is done again and the
  results say so. A person presses Return for each task, because our simulated keys don't reach Skydive. Its microphone is muted, since listening uses up the plan's allowance.
- **Everything is published,** misses included, with the date, versions, plan and computer.

There are also four longer tasks (`--longer`), written after Squawl was tuned on the twelve. They're timed the same way and
reported separately.

We count, in this order: tasks solved, then the middle time of the solved tries, then how often someone had to help.

## What it can't tell you

Twelve tasks are a small sample, one computer is one computer, and we make one of the contestants. The tasks need
nothing private, so they leave out mail, calendars and real shops. Run it yourself and tell us what you get.

## Run it

```sh
python race/run.py squawl                    # all twelve, three tries each
python race/run.py squawl --only haiku --tries 1
python race/run.py skydive                   # shows you the text to hand over, and times it
python race/run.py skydive --hand-over       # fills in Skydive's text box. You press Return
python race/run.py squawl --longer           # the four longer ones
python race/run.py squawl --fastest          # the second run. For Skydive, set its Action speed first
python race/compare.py race/results/<files>  # puts the results side by side
```

Close your own windows first, terminals too. An agent may use a terminal, but has to open it itself. These agents send what's on the screen to the company that runs them. Only the `Race`
folder on your desktop and your light or dark setting are changed, and the setting is put back. After every try the
script closes what was opened: practice pages, terminals, System Settings. On a Mac, allow Terminal to control the browser
when it asks.
