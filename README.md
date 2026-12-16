<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/squawl/squawl/main/art/squawl/logo/wordmark-on-dark.svg">
    <img alt="Squawl" src="https://raw.githubusercontent.com/squawl/squawl/main/art/squawl/logo/wordmark.svg" width="360">
  </picture>
</p>

# Squawl

An open-source AI agent that uses your devices for you, starting with your computer. Say "Hey Squawl" or type a task. It looks at the screen, clicks, types and reports back. [squawl.ai](https://squawl.ai)

<a href="https://squawl.ai/#demo"><img src="https://raw.githubusercontent.com/squawl/squawl/main/web/media/demo-card.jpg" alt="Watch Squawl draw a landscape from one spoken request (2 minute video)" width="100%"></a>

> Early. Works on Linux (X11) and macOS, voice included. Wayland, Windows, phones and smart homes come next.

## Install

```sh
sudo apt install xdotool xclip pipx   # Linux
brew install pipx                     # macOS
pipx install "squawl[all]"
export SQUAWL_ANTHROPIC_API_KEY=sk-ant-...   # or SQUAWL_OPENAI_API_KEY
```

Needs Python 3.10+. `[all]` adds voice and the on-screen mascot. Other ways to add a key are in the [setup guide](https://squawl.ai/setup.html). On a Mac, also [allow Terminal](https://squawl.ai/setup.html#mac) to see the screen and use the mouse.

## Use

```sh
squawl "rename the files on my desktop to lowercase"   # one task
squawl                                                 # chat
squawl --voice                                         # talk and hear answers
```

Squawl asks before every action. Say or type yes or no. Anything but a clear yes is a no, and Squawl takes what you said into account. "Keep going" approves the rest of the task, and adding "don't ask" to a request skips the questions for that task. "Squawl, ask me" brings them back. `--auto` never asks.

You can keep typing or talking while it works. New requests wait their turn, and Squawl pauses while you use the keyboard or mouse, then returns to its own window. "Slow down" and "speed up" change its pace.

**Voice.** Speech is transcribed on your device and the audio never leaves it. Say "Hey Squawl" to start. You don't need the name for 8 seconds after an answer, or while it works. In those moments the model reads what you said to decide whether it was for Squawl. If it can't tell after an answer, Squawl asks. If you get cut off mid-sentence, it waits for the rest, then asks for it. "Stop" or Ctrl+Alt+X (Ctrl+Option+X on a Mac) stops it mid-task. Squawl says the short version and shows the rest. If it mispronounces a name, add a line like `Nguyen = win` to `~/.config/squawl/say.txt`. Mic trouble? Run `squawl --mic-test`.

**On screen.** Squawl floats over your windows, out of the way of clicks and hidden from its own screenshots. Its eye follows your pointer, so "what's this?" works. Point at a long reply to open it. Rename and recolor it with `--name Pixel --color "#FF7EB6"`.

| Option | |
|---|---|
| `--speak` | Type and hear answers |
| `--listen key` | Microphone off until you press Ctrl+Alt+Space, or Squawl asks you something |
| `--no-overlay` | Hide the mascot |
| `--own-desktop` | Linux: work on an invisible desktop of its own, even while yours is locked or you're logged out. Needs `sudo apt install xvfb openbox xauth`. Snap apps, like Ubuntu's Firefox, don't start there |
| `--sounds` | `bubbles`, `droid`, `murmur` and more, or `off`. Hear them with `--sound-test` |
| `--provider` | `anthropic` or `openai` (default: whichever key is set) |
| `--model` | Default `claude-opus-5-5` or `gpt-6.2-sol` |
| `--effort` | `low` to `max`. Default `low` for Claude and `high` for OpenAI. Try `high` if a hard task goes wrong |
| `--pace` | `calm`, `normal`, `fast`, or the most clicks per second, like `20` |
| `--timings` | Show how long the model, you and each action took |
| `--fast` | Claude fast mode, quicker at twice the price |
| `--full-pictures` | Send whole screenshots. By default their empty parts are left out, which is cheaper |

Every setting has an environment variable too. See the [setup guide](https://squawl.ai/setup.html#settings).

## Safety

Squawl drives your real mouse and keyboard and sends screenshots to the model.

- Keep confirmations on until you trust it, and use a VM or spare account for anything risky.
- Don't leave secrets on screen.
- Web pages and documents can carry text meant to trick it. It asks before purchases, messages, deletions and passwords, but don't rely on that alone. If a page tries to give it orders, it warns you and goes back to asking. Squawl can't type or click in the terminal where you answer it.

## How it's built

A provider (`src/squawl/providers/`) turns a model's actions into `Computer` calls. A device is a `Backend` subclass (`src/squawl/backends/`). New models, platforms and devices are one file each. `fold.py` makes pictures of the screen smaller, and `steps.py` is the short language Claude acts in.

## Roadmap

- [x] Linux X11, macOS, voice, spoken confirmations, on-screen mascot
- [ ] Wayland and Windows
- [ ] MCP plugins for browser, shell and files
- [ ] Android over ADB, Home Assistant, MQTT

## Contributing

Issues and pull requests welcome, new backends especially. Read [CONTRIBUTING.md](CONTRIBUTING.md) and sign off commits with `git commit -s` ([DCO](DCO)). Logos and art are in [`art/`](art/README.md).

```sh
git clone https://github.com/squawl/squawl.git && cd squawl
pip install -e ".[all,dev]" && pytest
```

## License

The code is MIT. The Squawl name, logo and mascot aren't part of that: please don't use them for other projects. [What's fine and what isn't](TRADEMARKS.md).
