title: How fast is Squawl?
date: 2026-12-15
by: guycipher
summary: We timed the parts we control. Pasting beats typing by a wide margin, and screenshots are ready much sooner.

When Squawl feels slow, it's usually waiting for the model to think. The rest is on us, so we timed it.

## Writing code

Squawl used to type everything, key by key. That's fine for a search box and painful for a file. Now it pastes
anything long, then puts your clipboard back.

```chart
title: Putting 2,064 characters into an editor
unit: s
Typed | {type}
Pasted | {paste_text}
```

Pasting has a second benefit. Editors like to help while you type, with extra spaces and closing brackets.
Pasted code arrives exactly as written.

## Looking at the screen

Squawl takes a screenshot before most steps. Version 0.1.0 squeezed each one as small as possible, which took longer
than it saved. We now use a lighter setting.

```chart
title: Getting one screenshot ready to send
unit: s
Version 0.1.0 | {png_before}
Now | {png_after}
```

The file grows by {png_growth}%. On a task with 40 screenshots, it saves about {png_saved} seconds.

## Clicking

Version 0.1.0 managed about 5 clicks a second. Now you choose the pace.

| Pace | Clicks per second |
|---|---|
| `calm` | {calm} |
| `normal` | {normal} |
| `fast` | {fast} |

Every click landed in the right place, in the right order. Real apps will take them more slowly, and most tasks
need a handful of clicks, not thousands. It matters when you ask for a grid of 200 dots.

## What about Skydive?

OpenAI says [Skydive](https://openai.com/index/meet-skydive/) takes about 2 minutes per task on a test called
OSWorld 2.1. We haven't run that test yet, so we have no number to put next to theirs. The clicks above aren't a
fair comparison either: they leave out the thinking.

When we've run it, the result goes here, whoever wins. Until then, [this page](/compare.html) covers the differences
we can check.

## Try it yourself

Timed on an {cpu}, on a private screen with no model involved. Each number is the middle of three or more runs.

```sh
sudo apt install xvfb xdotool xclip
python tests/bench.py
```

The [results file]({file}) is in the repo.
