"""Runs in the background every 30 min (via launchd).

- From the morning hour on, makes sure today's lesson exists (generates it if not).
- Shows a reminder: "Open" / "Later" (2 h) / "Not today".
  If you ignore the reminder it counts as "Later".
- Stays quiet once you've opened today's lesson, or after the quiet hour.
"""
import datetime as dt
import subprocess
import sys

import core


def dialog(title, text):
    script = f'''display dialog "{text}" with title "{title}" buttons {{"Hoy no", "Más tarde", "¡Vamos!"}} default button "¡Vamos!" giving up after 900'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    out = r.stdout
    if "¡Vamos!" in out:
        return "open"
    if "Hoy no" in out:
        return "dismiss"
    return "later"  # "Más tarde", ignored, or dialog failed


def main(force=False):
    cfg = core.config()
    now = dt.datetime.now()
    if not force and not (cfg["morning_hour"] <= now.hour < cfg["quiet_hour"]):
        return
    date = core.today()

    lesson = core.generate(date)  # no-op if it already exists
    if not lesson:
        return  # still generating elsewhere; next tick will catch it

    con = core.db()
    row = con.execute("SELECT opened_at FROM lessons WHERE date=?", (date,)).fetchone()
    if row and row["opened_at"]:
        return
    if core.get_state(con, "dismissed") == date:
        return
    snooze = core.get_state(con, "snooze_until")
    if not force and snooze and dt.datetime.fromisoformat(snooze) > now:
        return

    title = lesson.get("title", "Tu conversación de hoy").replace('"', "'").replace("\\", "")
    choice = dialog("Español del día ☕", f"¡Buen día! Ya está lista la charla de hoy:\\n\\n«{title}»\\n\\n¿La leemos?")
    if choice == "open":
        subprocess.run(["open", f"http://localhost:{cfg['port']}"])
    elif choice == "dismiss":
        core.set_state(con, "dismissed", date)
    else:
        until = dt.datetime.now() + dt.timedelta(minutes=cfg["snooze_minutes"])
        core.set_state(con, "snooze_until", until.isoformat(timespec="seconds"))


if __name__ == "__main__":
    main(force="--force" in sys.argv)
