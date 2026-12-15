# Contributing to Squawl

Thanks for helping. Bug reports, fixes, new backends and new devices are all welcome.

## Before you start

Open an issue for anything bigger than a small fix, so we can agree on the approach before you write it.

Sign off every commit with `git commit -s`. That adds a `Signed-off-by` line certifying the [Developer Certificate of Origin](DCO): you wrote the change, or have the right to submit it, under the project's MIT license. Pull requests with unsigned commits fail the DCO check. Forgot? Run `git rebase --signoff main` and force-push.

## Setup

```sh
git clone https://github.com/squawl/squawl.git
cd squawl
python -m venv .venv
.venv/bin/pip install -e ".[all,dev]"
.venv/bin/pytest
```

`tests/test_x11.py` drives the real mouse and keyboard code on a private, invisible screen. It's skipped without `sudo apt install xvfb xdotool xclip`. New backends should get a test like it, one that brings its own window instead of relying on an installed app.

Run Squawl from source with `.venv/bin/squawl`. Keys and settings are in [squawl.ai/setup.html](https://squawl.ai/setup.html).

## Where things go

- A new platform or device is a `Backend` subclass in `src/squawl/backends/`. Start from `base.py` and copy the shape of `x11.py`.
- A new model provider goes in `src/squawl/providers/` and turns its model's actions into `Computer` calls.
- Art comes from `art/character.py`. Edit that and run `python art/character.py`. Don't edit the generated SVGs or `src/squawl/overlay/page.html` by hand.
- The website is `web/`. It deploys on every push to `main`.

## Pull requests

- Keep each one to one change.
- Add or update tests. `pytest` must pass.
- Squawl clicks and types on real devices. Anything that widens what it can do without asking needs a clear reason in the pull request.

## Writing

Code comments, docs and the website use short, plain sentences. Say what it does and stop.

Commit messages follow the Linux kernel style. A short subject in the imperative mood, no prefixes like `feat:`, a blank line, a few lines of plain prose on what changed and why, then your sign-off.

```
Add a Wayland backend

Wayland blocks synthetic input from ordinary clients, so this goes
through the xdg-desktop-portal RemoteDesktop interface and asks the
user for permission the first time Squawl runs.

Signed-off-by: Your Name <you@example.com>
```

## Security

Found a way to make Squawl act without permission, leak screenshots or audio, or run code it shouldn't? Don't open a public issue. Report it privately through GitHub's security advisories on the repository.
