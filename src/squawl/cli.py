"""Command line entry point.

  squawl "do something"     one task
  squawl                    chat by typing
  squawl --voice            talk to Squawl ("Hey Squawl, ..."); it talks back
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import sys
import threading

from . import __version__, config, desktop, hotkeys, name, pace, popup, sounds
from .backends import detect
from .computer import Computer
from .phrases import parse_answer
from .presence import Presence
from .providers import PROVIDERS, create_agent, create_judge, default_model, detect_provider
from .providers.common import DEFAULT_EFFORT
from .session import Session, describe, details, visible
from .voice.addressed import strip_name

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"


# What a key press means at a yes/no question. Enter alone is a yes only where the prompt shows [Y/n].
_SHORT = {"": "yes", "y": "yes", "n": "no", "a": "keep going"}


def _describe(name: str, args: dict) -> str:
    if name in ("type", "paste_text", "click_points"):
        return describe(name, args)
    return f"{name} {json.dumps(args)}" if args else name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="squawl", description="Squawl operates your devices for you.")
    parser.add_argument("task", nargs="*", help="what to do; leave empty to chat")
    parser.add_argument("--voice", action="store_true", help='talk to Squawl ("Hey Squawl, ...") and hear its answers')
    parser.add_argument("--speak", action="store_true", help="type to Squawl but hear its answers")
    parser.add_argument("--mic-test", action="store_true", help="check your microphone: shows your level and what Squawl hears")
    parser.add_argument("--listen", choices=["always", "key"], help="with --voice: listen all the time, or keep the microphone off until you "
                                                                  "press the talk key (default: $SQUAWL_LISTEN, else always)")
    parser.add_argument("--no-overlay", action="store_true", help="don't show Squawl on the screen")
    parser.add_argument("--sounds", metavar="SET", help="which sounds Squawl makes, or off (default: $SQUAWL_SOUNDS, else bubbles)")
    parser.add_argument("--sound-test", action="store_true", help="hear Squawl's sounds, and list the sets")
    parser.add_argument("--own-desktop", action="store_true", help="Linux: work on an invisible desktop of its own, so you can use yours, lock it or log out")
    parser.add_argument("--name", help="what you call your Squawl, e.g. 'Pixel' (default: $SQUAWL_NAME, else Squawl)")
    parser.add_argument("--color", help="Squawl's color, e.g. '#FF7EB6' (default: $SQUAWL_COLOR)")
    parser.add_argument("--auto", action="store_true", help="don't ask before each action (use with care)")
    parser.add_argument("--provider", choices=PROVIDERS, help="which AI to use (default: $SQUAWL_PROVIDER, else whichever key is set)")
    parser.add_argument("--model", help="model name (default: $SQUAWL_MODEL, else depends on the provider)")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], help="how hard the model thinks (default: low for Claude, high for OpenAI)")
    parser.add_argument("--fast", action="store_true", help="Claude fast mode: quicker replies, costs 2x (good for demos)")
    parser.add_argument("--full-pictures", action="store_true", help="send whole screenshots, with their empty parts (costs more)")
    parser.add_argument("--pace", help="how fast Squawl works: calm, normal, fast, or the most clicks per second, e.g. 20 "
                                       "(default: $SQUAWL_PACE, else normal)")
    parser.add_argument("--timings", action="store_true", help="show how long each step takes, to find what's slow")
    parser.add_argument("--max-steps", type=int, default=60)
    parser.add_argument("--version", action="version", version=f"squawl {__version__}")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # show output right away, even when piped
    config.load()  # ~/.config/squawl/env, so keys work however Squawl is started
    config.legacy()  # SAL_ variables from before the rename
    if args.name:
        os.environ["SQUAWL_NAME"] = args.name
    args.color = args.color or os.environ.get("SQUAWL_COLOR")
    if args.mic_test:
        return mic_test()
    try:
        args.pace = pace.parse(args.pace or os.environ.get("SQUAWL_PACE") or "normal")
        args.sounds = sounds.choose(args.sounds)
    except ValueError as exc:
        print(f"squawl: {exc}", file=sys.stderr)
        return 1
    if args.sound_test:
        return sounds.test(args.sounds)
    if args.own_desktop:
        args.no_overlay = True  # nobody would see it there
        try:
            with desktop.own():
                return _start(args)
        except RuntimeError as exc:
            print(f"squawl: {exc}", file=sys.stderr)
            return 1
    return _start(args)


def _start(args) -> int:
    try:
        provider = args.provider or detect_provider()
        model = args.model or default_model(provider)
        backend = detect()
        # The terminal you type in. Noted now, before loading anything gives you time to switch windows.
        home = backend.active_window() if sys.stdin.isatty() and not args.own_desktop else None
    except RuntimeError as exc:
        print(f"squawl: {exc}", file=sys.stderr)
        return 1

    def run(presence: Presence) -> int:
        return _run(args, provider, model, backend, presence, home)

    if not args.no_overlay:
        from . import overlay

        if overlay.available():
            return overlay.run(run, color=args.color)
        print(f"{DIM}(No on-screen Squawl. Reinstall with  pipx install --force \"squawl[all]\")  {RESET}", file=sys.stderr)
    return run(Presence())


def _run(args, provider: str, model: str, backend, presence: Presence, home: str | None = None) -> int:
    interactive = sys.stdin.isatty()
    if args.sounds:
        try:
            presence = sounds.Sounds(presence, args.sounds, speaks=args.voice or args.speak)
        except ImportError:
            pass  # sounds come with the voice extras
        except ValueError as exc:
            print(f"squawl: {exc}", file=sys.stderr)
            return 1

    def confirm(name: str, action_args: dict) -> bool | str:
        if not interactive:
            print(f"squawl: can't ask before {name}: no keyboard here. Use --voice to answer out loud, "
                  f"run Squawl in a terminal, or --auto.", file=sys.stderr)
            return False
        if session.trust_task:
            return True
        more = details(name, action_args)
        presence.state("asking", f"May I {describe(name, action_args)}?" + (f"\n```\n{more}\n```" if more else ""))
        for line in more.splitlines():
            print(f"  | {line}")
        backend.save_focus()
        answer = input(f"{BOLD}Allow{RESET} {_describe(name, action_args)}? [Y/n/a/q] {DIM}(a = keep going){RESET} ").strip()
        if answer.lower() == "q":
            raise KeyboardInterrupt
        backend.restore_focus()
        ok, trust = parse_answer(_SHORT.get(answer.lower(), answer))
        if trust:
            session.keep_going()
        presence.state("working" if ok else "thinking")
        return ok or answer

    computer = Computer(backend, confirm=None if args.auto else confirm, presence=presence, fold=not args.full_pictures)
    computer.gap = args.pace
    computer.home = home
    if args.timings:
        computer.on_timing = lambda n, model_, you, action: print(
            f"{DIM}  {n}: model {model_:.1f} s, you {you:.1f} s, action {action:.1f} s{RESET}")
    presence.device(backend.kind)
    backend.mascot = presence if presence.window() else None
    extra = {}
    chat = None  # the Session, once a chat starts: questions are then asked and answered through it
    if provider == "openai":
        def approve(message: str) -> bool:
            if chat:
                return chat.ask_user(f"Safety check: {message} Continue?") is True
            presence.state("asking", message)
            backend.save_focus()
            ok = input(f"{BOLD}Safety check:{RESET} {message}\nContinue? [y/N] ").strip().lower() in ("y", "yes")
            backend.restore_focus()
            return ok

        extra["approve_safety_check"] = approve

    def progress(text: str) -> None:
        print(f"{DIM}… {visible(text)}{RESET}")
        presence.progress(text)

    try:
        agent = create_agent(
            provider, computer=computer, model=model, effort=args.effort or DEFAULT_EFFORT[provider], max_steps=args.max_steps, fast=args.fast,
            spoken=args.voice or args.speak,
            on_text=lambda t: print(f"{BOLD}{name()}:{RESET} {visible(t)}"),
            on_progress=progress,
            on_action=(lambda n, a: print(f"{DIM}→ {_describe(n, a)}{RESET}")) if args.auto else (lambda n, a: None),
            **extra,
        )
    except RuntimeError as exc:
        print(f"squawl: {exc}", file=sys.stderr)
        return 1

    speaker = listener = judge = None
    if args.voice or args.speak:
        try:
            from .voice.speak import Speaker

            speaker = Speaker()
            if args.voice:
                from .voice.listen import Listener

                listener = Listener(by_key=(args.listen or os.environ.get("SQUAWL_LISTEN", "always")).strip().lower() == "key")
                judge = create_judge(provider, model)
                if isinstance(presence, sounds.Sounds):
                    presence.hears(listener)
        except ImportError:
            print('squawl: voice needs the voice extras. Reinstall with  pipx install --force "squawl[all]"', file=sys.stderr)
            return 1

    session = Session(agent, computer, presence, speaker=speaker, listener=listener, judge=judge,
                      log=lambda t: print(f"{DIM}{visible(t)}{RESET}"))
    if not args.task:
        # A chat runs tasks in the background, so you can type or talk while Squawl works.
        # Its questions are answered the same way, and you type in this window.
        chat = session
        if not args.auto:
            computer.confirm = session.confirm
            if not args.voice:
                session.popup = popup.beside(backend, home)

    def talk_key() -> None:
        listener.push_to_talk()
        presence.state("listening")
        if isinstance(presence, sounds.Sounds):
            presence.play("wake")

    nobody_there = args.own_desktop and not desktop.YOURS  # logged out: there's no keyboard to listen to
    try:
        keys = None if nobody_there else hotkeys.start(on_stop=session.stop, on_talk=talk_key if listener else None)
    except Exception as exc:  # no X server access, etc.: the terminal still works
        keys = None
        print(f"{DIM}(hotkeys unavailable: {exc}){RESET}", file=sys.stderr)

    stop_key = "Ctrl+C" if nobody_there else hotkeys.pretty(os.environ.get("SQUAWL_STOP_KEY", hotkeys.STOP_KEY))
    print(f"{DIM}Squawl {__version__} · {backend.name} · {provider}: {model}{' (fast)' if args.fast and provider == 'anthropic' else ''} · "
          f"{'auto' if args.auto else 'asks before each action'} · {stop_key} stops {name()}{RESET}")
    try:
        if args.task:
            session.ask(" ".join(args.task))
            if args.timings:
                u = agent.usage
                print(f"{DIM}  total: {u['calls']} calls, {u['in']} in, {u['cached']} cached, {u['written']} written, {u['out']} out{RESET}")
            return 0
        if listener:
            talk = hotkeys.pretty(os.environ.get("SQUAWL_TALK_KEY", hotkeys.TALK_KEY))
            if listener.by_key:
                print(f"{BOLD}Press {talk} to talk.{RESET} The microphone ({listener.mic_name}) is off until then. You can also type.")
            else:
                print(f'{BOLD}Listening{RESET} on {listener.mic_name}. Say "Hey {name()}, ..." or press {talk}. You can also type.')
            threading.Thread(target=_typed, args=(session, True), daemon=True).start()
            session.listen_forever()
            return 0
        presence.state("idle")
        return _typed(session, False)
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
        return 130
    finally:
        if keys:
            keys.stop()
        if listener:
            listener.close()
        if isinstance(presence, sounds.Sounds):
            presence.finish()


def mic_test() -> int:
    """Show the microphone level and transcribe what's said, until Ctrl+C."""
    try:
        from .voice.listen import Listener
    except ImportError:
        print('squawl: voice needs the voice extras. Reinstall with  pipx install --force "squawl[all]"', file=sys.stderr)
        return 1
    from .voice.addressed import check

    listener = Listener()
    print(f"{BOLD}Microphone:{RESET} {listener.mic_name}")
    print(f"{DIM}Pick another with SQUAWL_MIC (part of its name{'' if sys.platform == 'darwin' else ', from `pactl list short sources`'}). Ctrl+C to stop.{RESET}")
    if sys.platform == "darwin":
        print(f"{DIM}If the level never moves, allow Terminal in System Settings > Privacy & Security > Microphone.{RESET}")
    print(f'Say something, like "Hey {name()}, what time is it?"\n')

    def meter() -> None:
        while True:
            bar = "#" * int(listener.level * 30)
            print(f"\r  level [{bar:<30}]", end="", flush=True)
            threading.Event().wait(0.1)

    threading.Thread(target=meter, daemon=True).start()
    try:
        for text in listener.utterances():
            meant, request = check(text)
            print(f"\r  heard: {text}   {DIM}({'for ' + name() if meant else 'not for ' + name()}){RESET}" + " " * 10)
    except KeyboardInterrupt:
        print()
    return 0


def _typed(session: Session, background: bool) -> int:
    while True:
        try:
            text = input("" if background else f"{BOLD}you>{RESET} ").strip()
        except EOFError:
            return 0
        if not text:
            continue
        if session.answer(_SHORT.get(text.lower(), text)):  # a yes/no to Squawl's question
            continue
        if text in ("exit", "quit"):
            session.presence.close()
            if background:
                atexit._run_exitfuncs()  # leaving this way skips them
                os._exit(0)
            return 0
        session.take(strip_name(text) or text)


if __name__ == "__main__":
    sys.exit(main())
