"""What's in a Linux window, from AT-SPI: the service screen readers use.

Asking about elements one at a time takes hundreds of round trips, so this fetches an app's whole list
in one call (Cache.GetItems) and then asks only where the ones that are showing are.
https://documentation.ubuntu.com/desktop/en/latest/reference/accessibility/dbus/org.a11y.atspi.Cache
"""

from __future__ import annotations

from .base import Element

ROLES = {43: "button", 62: "button", 7: "checkbox", 44: "radio button", 61: "text field", 79: "text field", 40: "password field", 88: "link",
         33: "menu", 35: "menu item", 8: "menu item", 45: "menu item", 11: "combo box", 29: "text", 116: "text", 83: "heading", 73: "text",
         27: "image", 26: "icon", 32: "row", 56: "cell", 91: "row", 37: "tab", 51: "slider", 52: "number field"}
WINDOWS = {23, 16, 69, 2, 19}  # frame, dialog, window, alert, file chooser
TYPED = {"text field", "number field", "combo box"}
TICKED = {"checkbox", "radio button"}
ACTIVE, CHECKED, SELECTED, SENSITIVE, SHOWING = 1, 4, 23, 24, 25
MOST = 150  # elements to ask the position of
A = "org.a11y.atspi."
ROOT = "/org/a11y/atspi/accessible/root"


class Atspi:
    """Raises if there's no accessibility service, or its library isn't installed."""

    def __init__(self) -> None:
        from jeepney.io.blocking import open_dbus_connection

        session = open_dbus_connection(bus="SESSION")
        try:
            address = self._send(session, "org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress")[0]
        finally:
            session.close()
        self._bus = open_dbus_connection(bus=address)
        self._apps: dict[int, str] = {}  # process -> its name on the bus
        # Apps only keep their list while somebody is listening. It ends with this connection.
        self.ask("org.a11y.atspi.Registry", "/org/a11y/atspi/registry", A + "Registry", "RegisterEvent", "sass", ("object:children-changed", [], ""))

    @staticmethod
    def _send(connection, to: str, path: str, interface: str, method: str, signature: str | None = None, body: tuple = (), timeout: float = 0.5):
        from jeepney import DBusAddress, MessageType, new_method_call

        call = new_method_call(DBusAddress(path, to, interface), method, signature, body or ())
        reply = connection.send_and_get_reply(call, timeout=timeout)
        if reply.header.message_type is MessageType.error:
            raise LookupError(str(reply.body)[:100])
        return reply.body

    def ask(self, to: str, path: str, interface: str, method: str, signature: str | None = None, body: tuple = ()):
        return self._send(self._bus, to, path, interface, method, signature, body)

    def _app(self, pid: int) -> str | None:
        if pid not in self._apps:
            for name, _ in self.ask("org.a11y.atspi.Registry", ROOT, A + "Accessible", "GetChildren")[0]:
                owner = self.ask("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", (name,))[0]
                self._apps[owner] = name
        return self._apps.get(pid)

    def _box(self, ref: tuple[str, str]) -> tuple[int, int, int, int]:
        x, y, w, h = self.ask(*ref, A + "Component", "GetExtents", "u", (0,))[0]  # 0: on the screen
        return x, y, x + w, y + h

    def elements(self, pid: int, window: tuple[int, int, int, int]) -> list[Element] | None:
        """What's showing in the app's active window, which X says is at `window`."""
        app = self._app(pid)
        if not app:
            return None
        items = {}
        for item in self.ask(app, "/org/a11y/atspi/cache", A + "Cache", "GetItems")[0]:
            ref, parent, (name, role, described, states) = tuple(item[0]), tuple(item[2]), item[-4:]
            items[ref] = parent, name.strip() or described.strip(), role, states[0] | (states[1] << 32 if len(states) > 1 else 0)

        def has(state: int, flags: int) -> bool:
            return bool(flags >> state & 1)

        front = next((ref for ref, (_, _, role, flags) in items.items() if role in WINDOWS and has(ACTIVE, flags)), None)
        if not front:
            return None
        there = self._box(front)
        # Some toolkits count from their own window's corner. Those positions would send clicks elsewhere.
        if abs(there[0] - window[0]) > 80 or abs(there[1] - window[1]) > 80 or there[2] - there[0] < 10:
            return None

        inside = {front: True}

        def within(ref: tuple[str, str]) -> bool:
            trail = []
            while ref not in inside and ref in items and len(trail) < 200:
                trail.append(ref)
                ref = items[ref][0]
            answer = inside.get(ref, False)
            inside.update(dict.fromkeys(trail, answer))
            return answer

        found = []
        for ref, (_, name, number, flags) in items.items():
            role = ROLES.get(number)
            if not role or not has(SHOWING, flags) or not (name or role in TYPED | TICKED | {"password field"}) or not within(ref):
                continue
            if len(found) == MOST:
                break
            try:
                box = self._box(ref)
                box = max(box[0], there[0]), max(box[1], there[1]), min(box[2], there[2]), min(box[3], there[3])
                if box[2] - box[0] < 4 or box[3] - box[1] < 4:
                    continue
                note = [self.ask(*ref, A + "Text", "GetText", "ii", (0, 200))[0].strip()] if role in TYPED else []  # never a password
            except (LookupError, OSError, TimeoutError):
                continue
            note += ["on" if has(CHECKED, flags) else "off"] if role in TICKED else []
            note += ["selected"] if has(SELECTED, flags) else []
            note += [] if has(SENSITIVE, flags) else ["can't be used now"]
            found.append(Element(role, name, box, ", ".join(n for n in note if n and n != name), ref))
        return sorted(found, key=lambda e: (e.box[1], e.box[0]))

    def unchanged(self, element: Element) -> bool:
        name = self.ask(*element.handle, "org.freedesktop.DBus.Properties", "Get", "ss", (A + "Accessible", "Name"))[0][1].strip()
        box = self._box(element.handle)
        return name == element.name and box[0] <= element.box[0] and box[1] <= element.box[1] and box[2] >= element.box[2] and box[3] >= element.box[3]
