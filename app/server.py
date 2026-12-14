"""Local web server for the daily lesson page. Runs at http://localhost:<port>."""
import csv
import io
import json
import re
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import core

STATIC = core.ROOT / "app" / "static"
gen_error = {"msg": None}


def generate_in_background(date):
    def run():
        try:
            gen_error["msg"] = None
            core.generate(date)
        except Exception as e:
            gen_error["msg"] = str(e)
            traceback.print_exc()
    threading.Thread(target=run, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else (
            body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode())
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def trusted(self, post=False):
        """Only answer the lesson page itself: blocks other websites from using this server through the browser
        (cross-site requests and DNS rebinding). POSTs must be JSON, which browsers won't send cross-site."""
        hosts = {f"{h}:{core.config()['port']}" for h in ("localhost", "127.0.0.1")}
        origin = self.headers.get("Origin")
        if self.headers.get("Host") not in hosts or (origin and origin not in {f"http://{h}" for h in hosts}):
            return False
        return not post or (self.headers.get("Content-Type") or "").startswith("application/json")

    # ------------------------------------------------------------ GET
    def do_GET(self):
        if not self.trusted():
            return self.send(403, {"error": "forbidden"})
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path in ("/", "/index.html"):
                return self.send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if url.path.startswith("/audio/"):  # /audio/<lesson id>/<line>.wav
                parts = url.path.split("/")
                if (len(parts) == 4 and re.fullmatch(r"\d{4}-\d\d-\d\d(-\d+)?", parts[2])
                        and re.fullmatch(r"\d+\.wav", parts[3]) and (core.AUDIO / parts[2] / parts[3]).is_file()):
                    return self.send(200, (core.AUDIO / parts[2] / parts[3]).read_bytes(), "audio/wav")
                return self.send(404, {"error": "no audio"})
            if url.path == "/api/lesson":
                return self.get_lesson(q.get("date"))
            if url.path == "/api/lessons":
                con = core.db()
                rows = con.execute("""SELECT l.*, (SELECT COUNT(*) FROM marks m WHERE m.date=l.date) AS marked
                                      FROM lessons l ORDER BY date DESC""").fetchall()
                return self.send(200, [dict(r) for r in rows])
            if url.path == "/api/words":
                con = core.db()
                rows = con.execute("SELECT * FROM words ORDER BY known ASC, last_marked DESC").fetchall()
                return self.send(200, [dict(r) for r in rows])
            if url.path == "/api/export.csv":
                con = core.db()
                buf = io.StringIO()
                w = csv.writer(buf)
                for r in con.execute("SELECT term, meaning, register, note, context FROM words WHERE known=0"):
                    back = f"{r['meaning'] or ''}<br><i>{r['register'] or ''}</i> {r['note'] or ''}"
                    w.writerow([r["term"], back, r["context"] or ""])
                return self.send(200, buf.getvalue(), "text/csv; charset=utf-8",
                                 {"Content-Disposition": "attachment; filename=espanol-palabras.csv"})
            self.send(404, {"error": "not found"})
        except Exception as e:
            traceback.print_exc()
            self.send(500, {"error": str(e)})

    def get_lesson(self, date):
        date = date or core.current_lesson_id()
        lesson = core.load_lesson(date)
        con = core.db()
        if not lesson:
            if not date.startswith(core.today()):
                return self.send(404, {"error": "no lesson for that date"})
            if gen_error["msg"] and not core.LOCK.exists():
                return self.send(200, {"status": "error", "error": gen_error["msg"]})
            if not core.LOCK.exists():
                generate_in_background(date)
            return self.send(200, {"status": "generating"})
        con.execute("UPDATE lessons SET opened_at=COALESCE(opened_at,?) WHERE date=?", (core.now_iso(), date))
        con.commit()
        marks = [r["norm"] for r in con.execute("SELECT norm FROM marks WHERE date=?", (date,))]
        wr = con.execute("SELECT * FROM writing WHERE date=?", (date,)).fetchone()
        meta = con.execute("SELECT * FROM lessons WHERE date=?", (date,)).fetchone()
        known = [r["norm"] for r in con.execute("SELECT norm FROM words WHERE known=1")]
        return self.send(200, {
            "status": "ready", "lesson": lesson, "marks": marks, "known": known,
            "audio": core.audio_lines(date, len(lesson.get("lines", []))), "voice": core.config()["voice"],
            "writing": dict(wr) if wr else None, "meta": dict(meta) if meta else None,
        })

    # ------------------------------------------------------------ POST
    def do_POST(self):
        if not self.trusted(post=True):
            return self.send(403, {"error": "forbidden"})
        url = urlparse(self.path)
        try:
            b = self.body()
            con = core.db()
            if url.path == "/api/mark":
                n = core.norm(b["term"])
                existing = con.execute("SELECT id FROM words WHERE norm=?", (n,)).fetchone()
                if existing:
                    con.execute("""UPDATE words SET times_marked=times_marked+1, last_marked=?, known=0,
                                   meaning=COALESCE(?,meaning), register=COALESCE(?,register), note=COALESCE(?,note)
                                   WHERE norm=?""",
                                (b["date"], b.get("meaning"), b.get("register"), b.get("note"), n))
                else:
                    con.execute("""INSERT INTO words(term,norm,kind,meaning,register,note,context,first_date,last_marked)
                                   VALUES(?,?,?,?,?,?,?,?,?)""",
                                (b["term"].strip(), n, b.get("kind", "word"), b.get("meaning"), b.get("register"),
                                 b.get("note"), b.get("context"), b["date"], b["date"]))
                con.execute("INSERT OR IGNORE INTO marks VALUES(?,?)", (b["date"], n))
                con.commit()
                return self.send(200, {"ok": True})
            if url.path == "/api/update_word":
                n = core.norm(b["term"])
                con.execute("UPDATE words SET meaning=?, register=?, note=? WHERE norm=?",
                            (b.get("meaning"), b.get("register"), b.get("note"), n))
                con.commit()
                return self.send(200, {"ok": True})
            if url.path == "/api/unmark":
                n = core.norm(b["term"])
                con.execute("DELETE FROM marks WHERE date=? AND norm=?", (b["date"], n))
                row = con.execute("SELECT times_marked FROM words WHERE norm=?", (n,)).fetchone()
                if row and row["times_marked"] <= 1:
                    con.execute("DELETE FROM words WHERE norm=?", (n,))
                elif row:
                    con.execute("UPDATE words SET times_marked=times_marked-1 WHERE norm=?", (n,))
                con.commit()
                return self.send(200, {"ok": True})
            if url.path == "/api/known":
                con.execute("UPDATE words SET known=? WHERE id=?", (1 if b.get("known") else 0, b["id"]))
                con.commit()
                return self.send(200, {"ok": True})
            if url.path == "/api/explain":
                return self.send(200, core.explain(b["term"], b.get("context", ""), b.get("date")))
            if url.path == "/api/writing":
                fb = core.check_writing(b["prompt"], b["answer"])
                con.execute("INSERT OR REPLACE INTO writing VALUES(?,?,?,?,?)",
                            (b["date"], b["prompt"], b["answer"], json.dumps(fb, ensure_ascii=False), core.now_iso()))
                con.commit()
                return self.send(200, fb)
            if url.path == "/api/another":
                if core.LOCK.exists():
                    return self.send(409, {"error": "Ya estoy preparando una, esperá un toque."})
                lid = core.next_lesson_id()
                generate_in_background(lid)
                return self.send(200, {"id": lid})
            if url.path == "/api/feel":
                if b.get("feel") not in ("hard", "ok", "easy"):
                    return self.send(400, {"error": "feel must be hard, ok or easy"})
                con.execute("UPDATE lessons SET feel=? WHERE date=?", (b["feel"], b["date"]))
                con.commit()
                return self.send(200, {"ok": True})
            if url.path == "/api/complete":
                con.execute("UPDATE lessons SET completed_at=COALESCE(completed_at,?), quiz_score=? WHERE date=?",
                            (core.now_iso(), b.get("quiz_score"), b["date"]))
                con.commit()
                return self.send(200, {"ok": True})
            self.send(404, {"error": "not found"})
        except Exception as e:
            traceback.print_exc()
            self.send(500, {"error": str(e)})


if __name__ == "__main__":
    port = core.config()["port"]
    core.db()
    print(f"Español running at http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
