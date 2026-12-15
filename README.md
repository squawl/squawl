<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/squawl/squawl/main/art/squawl/logo/wordmark-on-dark.svg">
    <img alt="Squawl" src="https://raw.githubusercontent.com/squawl/squawl/main/art/squawl/logo/wordmark.svg" width="360">
  </picture>
</p>

# Squawl

An open-source AI agent that uses your devices for you, starting with your computer. Say "Hey Squawl" or type a task. It looks at the screen, clicks, types and reports back.

[squawl.ai](https://squawl.ai)

> Early. Linux on X11 works today, voice included. Wayland, macOS, Windows, phones and smart homes come next.

## Install

Needs Python 3.10+, Linux on X11 and `xdotool`.

```sh
sudo apt install xdotool pipx
pipx install "squawl[all]"
```

`[all]` adds the on-screen mascot (`overlay`) and voice (`voice`). Plain `squawl` is terminal only. `pip install` works too, inside a virtual environment. The first voice run downloads about 200 MB of models to `~/.local/share/squawl`.

Add an Anthropic or OpenAI key:

```sh
export SQUAWL_ANTHROPIC_API_KEY=sk-ant-...   # or SQUAWL_OPENAI_API_KEY
```

You can also run `ant auth login`, or put the key in `~/.config/squawl/env` (one `VAR=value` per line, `chmod 600`). The standard `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` work as a fallback. Full guide in [squawl.ai/setup.html](https://squawl.ai/setup.html).

## Use

```sh
squawl "rename the files on my desktop to lowercase"   # one task
squawl                                                 # chat
squawl --voice                                         # talk, hear answers
squawl --speak                                         # type, hear answers
squawl --auto "..."                                    # no confirmations
```

Squawl asks before every action. Answer yes or no, typed or spoken.

- "Keep going" (or `a` when typing) approves the rest of the task. The next task asks again.
- Add "don't ask" to a request to skip the questions for that task: "Hey Squawl, tidy my desktop, don't ask."
- "Squawl, ask me" mid-task brings the questions back.
- `--auto` never asks.

### Voice

Speech is transcribed on your device. Only requests meant for Squawl reach the model.

- "Hey Squawl, ..." is a request. So is the name anywhere in a sentence.
- After it answers, you have 8 seconds to reply without the name. Squawl checks whether you were talking to it and stays quiet if not.
- Ctrl+Alt+Space talks to Squawl without the name.
- "Squawl, stop" or Ctrl+Alt+X stops it mid-task, from any app.

Not heard? `squawl --mic-test` shows the mic, your level and what it hears. Pick a mic with `SQUAWL_MIC` (part of a name from `pactl list short sources`). Pick a [Piper voice](https://rhasspy.github.io/piper-samples/) with `SQUAWL_VOICE`.

### On your screen

Squawl floats over your windows. Clicks pass through it, and it hides during screenshots so the model never sees it. Its marks turn silver on dark backgrounds and black on light ones.

When idle, its eye follows your pointer. Say "what's this?" or "fix that" and Squawl gets the pointer position with the request. Otherwise the position stays on your device.

Rename and recolor it with `--name Pixel` and `--color "#FF7EB6"`, or `SQUAWL_NAME` and `SQUAWL_COLOR`. Then "Hey Pixel" works. Avoid everyday words as names. `--no-overlay` hides it.

### Options

| Option | |
|---|---|
| `--voice` | Talk and hear answers |
| `--speak` | Type and hear answers |
| `--name` | Its name (default `Squawl`) |
| `--color` | Its color (default blue) |
| `--no-overlay` | Hide it |
| `--auto` | Skip confirmations |
| `--provider` | `anthropic` or `openai`. Defaults to whichever key is set, Anthropic if both |
| `--model` | Defaults to `claude-opus-5-5` or `gpt-6.2-sol` |
| `--effort` | `low` to `max` (default `high`) |
| `--fast` | Claude fast mode. Quicker, twice the price |
| `--max-steps` | Model turns before giving up (default 60) |

Stop with Ctrl+Alt+X (`SQUAWL_STOP_KEY`), Ctrl+C in the terminal, or `q` at a confirmation.

### Demo

Squawl paints a landscape in KolourPaint and narrates as it goes.

```sh
sudo apt install kolourpaint
./examples/landscape.sh            # no confirmations
./examples/landscape.sh --careful  # with confirmations
```

It only sees the primary monitor. Keep the terminal on another screen when presenting.

## Safety

Squawl drives your real mouse and keyboard and sees your screen.

- Keep confirmations on until you trust it.
- Use a VM or a spare account for anything risky.
- Screenshots go to the model. Don't leave secrets on screen.
- Web pages and documents can carry text meant to trick it. Squawl asks before purchases, messages, deletions and passwords, but don't rely on that alone.

## Layout

```
src/squawl/
  cli.py            command line
  session.py        requests in, actions and replies out
  presence.py       how Squawl shows its state
  overlay/          the on-screen window
  voice/            listen.py, speak.py, addressed.py
  hotkeys.py        stop and talk keys
  providers/        claude.py, gpt.py
  computer.py       model actions to backend calls
  backends/         base.py, x11.py
```

A provider turns its model's actions into `Computer` calls. A device is a `Backend` subclass. New models, platforms and devices are one file each.

## Roadmap

- [x] Linux X11
- [x] Voice in and out, spoken confirmations
- [x] On-screen mascot, any name and color
- [ ] Wayland
- [ ] macOS and Windows
- [ ] MCP plugins for browser, shell and files
- [ ] Android over ADB, Home Assistant, MQTT

## Art

Logos, poses and avatars live in [`art/`](art/README.md). SVG, three colors, free to use.

## Contributing

Issues and pull requests welcome, new backends especially. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Sign off your commits with `git commit -s` ([DCO](DCO)).

To work from source:

```sh
git clone https://github.com/squawl/squawl.git
cd squawl
pip install -e ".[all,dev]"
pytest
```

## License

MIT
