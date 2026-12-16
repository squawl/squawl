title: Squawl races Skydive
date: 2026-12-15
by: guycipher
art: race 52
summary: Sixteen everyday tasks, three tries each, on the same Mac. The times came out almost even. Skydive solved every try and Squawl missed one.

[Skydive](https://openai.com/index/meet-skydive/) is OpenAI's agent that uses your computer for you. Squawl does the
same, and anyone can read its code. We gave both the same sixteen tasks and timed them.

```chart
title: Each task's middle time, added up (shorter is better)
unit: s
series: Squawl 0.3.0, Skydive on Fast
Twelve short tasks | {twelve_squawl} | {twelve_skydive}
Four longer tasks | {longer_squawl} | {longer_skydive}
All sixteen | {all_squawl} | {all_skydive}
```

On speed it's a tie, with Squawl's model on its lowest effort. On getting it right, Skydive was slightly better: it solved
all 48 tries, Squawl 47.

We make one of these two, so please check our work. The tasks, the script and every result are in the repo.

## The setup

| | Squawl | Skydive |
|---|---|---|
| Version | 0.3.0 | 26.1214.1002552 |
| Speed setting | `--fast --pace fast` | Action speed on Fast |
| Model | `claude-opus-5-5`, low effort | OpenAI's, built in |
| What we paid | ${race_cost} for all 48 tries | ChatGPT Pro, $100 a month |

Both ran on the same MacBook Pro (M5 Pro, macOS 26.6.2) on the evening of December 15, 2026.

Low is the least effort the model offers, so it spends the least time thinking. It's also what Squawl 0.3.0 uses
with Claude unless you change it. Fast mode isn't the default, and it doubles the price. Skydive has a faster model on
the $500 plan, which we didn't test.

## Twelve short tasks

```chart
title: Middle time of three tries
unit: s
series: Squawl 0.3.0, Skydive on Fast
Save prices and a total | {prices_squawl} | {prices_skydive}
Fix a letter | {letter_squawl} | {letter_skydive}
Sort files into folders | {sort_squawl} | {sort_skydive}
Fill in a form | {form_squawl} | {form_skydive}
Write and save a haiku | {haiku_squawl} | {haiku_skydive}
Rotate a picture | {rotate_squawl} | {rotate_skydive}
Answer from an article | {question_squawl} | {question_skydive}
Draw a circle | {circle_squawl} | {circle_skydive}
Rename six photos | {rename_squawl} | {rename_skydive}
Find the cheapest mug | {cheapest_squawl} | {cheapest_skydive}
Turn on dark mode | {dark_squawl} | {dark_skydive}
Find an invoice | {invoice_squawl} | {invoice_skydive}
```

Both solved {twelve_squawl_solved}. Squawl was well ahead on saving prices and fixing the letter. Skydive was about twice as
fast at finding the invoice and turning on dark mode.

## Four longer tasks

```chart
title: Middle time of the solved tries
unit: s
series: Squawl 0.3.0, Skydive on Fast
File an expense claim | {expenses_squawl} | {expenses_skydive}
Book a meeting | {meeting_squawl} | {meeting_skydive}
Update a guest list | {guests_squawl} | {guests_skydive}
Rename scanned receipts | {scans_squawl} | {scans_skydive}
```

Skydive solved {longer_skydive_solved}, Squawl {longer_squawl_solved}.

The miss was a meeting. Squawl found the right hour, then pressed Return while choosing it in the form. That
sent the form too early, with the wrong time. Squawl noticed, said so, and asked before booking again, but the wrong
booking had already gone in. [Version 0.3.1](https://github.com/squawl/squawl/releases/tag/v0.3.1)
fixes this, but the miss stays in these results. For forms that matter, still let Squawl ask before it acts, which it
does unless you use `--auto`.

## What this doesn't show

- **Small gaps mean nothing.** On six of the sixteen tasks the two were less than a second apart. One task took Squawl
  anywhere from 4.5 to 25.2 seconds.
- **We tuned Squawl on the twelve short tasks.** We wrote the longer ones afterwards. Two of them, the expense claim and
  the meeting, led to one new rule in Squawl: look before you send.
- **We changed the rules along the way.** They were public before the first run, and every change is in the
  [history](https://github.com/squawl/squawl/commits/main/race/README.md).
- **The clocks start slightly differently.** Squawl's includes starting the program. Skydive's starts when it takes the text,
  after a person presses Return.
- **It's sixteen tasks on one computer.** None of them involve mail, real shops or anything private.

## Every try

Seconds until the result was right. A script decided that, not the agents.

| Task | Squawl | Skydive |
|---|---|---|
| Save prices and a total | {prices_squawl_tries} | {prices_skydive_tries} |
| Fix a letter | {letter_squawl_tries} | {letter_skydive_tries} |
| Sort files into folders | {sort_squawl_tries} | {sort_skydive_tries} |
| Fill in a form | {form_squawl_tries} | {form_skydive_tries} |
| Write and save a haiku | {haiku_squawl_tries} | {haiku_skydive_tries} |
| Rotate a picture | {rotate_squawl_tries} | {rotate_skydive_tries} |
| Answer from an article | {question_squawl_tries} | {question_skydive_tries} |
| Draw a circle | {circle_squawl_tries} | {circle_skydive_tries} |
| Rename six photos | {rename_squawl_tries} | {rename_skydive_tries} |
| Find the cheapest mug | {cheapest_squawl_tries} | {cheapest_skydive_tries} |
| Turn on dark mode | {dark_squawl_tries} | {dark_skydive_tries} |
| Find an invoice | {invoice_squawl_tries} | {invoice_skydive_tries} |
| File an expense claim | {expenses_squawl_tries} | {expenses_skydive_tries} |
| Book a meeting | {meeting_squawl_tries} | {meeting_skydive_tries} |
| Update a guest list | {guests_squawl_tries} | {guests_skydive_tries} |
| Rename scanned receipts | {scans_squawl_tries} | {scans_skydive_tries} |

The raw files: Squawl [short](https://github.com/squawl/squawl/blob/main/race/results/squawl-fastest-20261216-002357.json) and
[longer](https://github.com/squawl/squawl/blob/main/race/results/squawl-fastest-20261216-003556.json), Skydive
[short](https://github.com/squawl/squawl/blob/main/race/results/skydive-fastest-20261216-030356.json) and
[longer](https://github.com/squawl/squawl/blob/main/race/results/skydive-fastest-20261216-032422.json). The same folder has our earlier runs, with older
versions of Squawl and one round of Skydive on Balanced.

## Run it yourself

You need a Mac, Python 3.10 or newer (the one macOS comes with is too old), and a spare half hour for each agent. In
System Settings, under Privacy & Security, allow Terminal under Accessibility and Screen Recording. Close your own windows
first. The [rules](https://github.com/squawl/squawl/blob/main/race/README.md) say what
the script touches.

```sh
git clone https://github.com/squawl/squawl && cd squawl
python3 -m venv .venv && .venv/bin/pip install squawl==0.3.0
```

Squawl needs an Anthropic key in `ANTHROPIC_API_KEY`. All 48 tries cost us ${race_cost}.

```sh
.venv/bin/python race/run.py squawl --fastest
.venv/bin/python race/run.py squawl --fastest --longer
```

Skydive needs ChatGPT Pro. Set its Action speed to Fast first. The script fills in each task, and you press Return.

```sh
.venv/bin/python race/run.py skydive --fastest --hand-over
.venv/bin/python race/run.py skydive --fastest --hand-over --longer
```

Then put the files it saved side by side:

```sh
.venv/bin/python race/compare.py race/results/YOUR-FILES.json
```

Got something different? [Tell us](https://github.com/squawl/squawl/issues), whoever wins.
