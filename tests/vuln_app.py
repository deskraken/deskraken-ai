"""Aplicación de laboratorio deliberadamente vulnerable para probar Deskraken Pentest.

No usar en producción. Escucha sólo en 127.0.0.1.
"""
import json
import sqlite3
import subprocess
import sys
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DB = Path(__file__).parent / "vuln_app.db"


def init_db():
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT, password TEXT, email TEXT);
    CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT, description TEXT);
    DELETE FROM users; DELETE FROM items;
    INSERT INTO users VALUES (1,'admin','admin123','admin@example.test');
    INSERT INTO users VALUES (2,'alice','alice123','alice@example.test');
    INSERT INTO users VALUES (3,'bob','bob123','bob@example.test');
    INSERT INTO items VALUES (1,'alpha','primer item');
    INSERT INTO items VALUES (2,'beta','segundo item');
    INSERT INTO items VALUES (3,'gamma','tercer item');
    """)
    con.commit()
    con.close()


ROOT = """<!doctype html><html><head><title>Vuln Lab</title></head><body>
<h1>Vuln Lab</h1>
<ul>
<li><a href="/search?q=alpha">Buscar</a></li>
<li><a href="/item?id=1">Item 1</a></li>
<li><a href="/api/users?id=1">Usuario 1</a></li>
<li><a href="/ping?host=127.0.0.1">Ping</a></li>
<li><a href="/fetch?url=http://example.com">Fetch</a></li>
<li><a href="/file?path=README.md">Archivo</a></li>
<li><a href="/admin">Admin</a></li>
</ul>
<form action="/search" method="get"><input name="q" value="alpha"><button>Buscar</button></form>
<form action="/login" method="post"><input name="username"><input name="password" type="password"><button>Entrar</button></form>
</body></html>"""

LOGIN = """<!doctype html><html><head><title>Login</title></head><body>
<h1>Login</h1><form action="/login" method="post">
<input name="username"><input name="password" type="password"><button>Entrar</button></form>
<p>{msg}</p></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status=200, body="", ctype="text/html; charset=utf-8", headers=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except BrokenPipeError:
            pass

    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(p.query))
        path = p.path
        if path == "/":
            self.send(200, ROOT, headers={"Set-Cookie": "session=insecure123; Path=/"})
        elif path == "/search":
            term = q.get("q", "")
            try:
                con = sqlite3.connect(DB)
                rows = con.execute(
                    "SELECT id,name,description FROM items WHERE name LIKE '%" + term + "%'").fetchall()
                con.close()
                body = "<h1>Resultados</h1><p>Consulta: " + term + "</p>"
                body += "".join(f"<div>{r[0]} - {r[1]} - {r[2]}</div>" for r in rows)
                self.send(200, body)
            except Exception as e:  # noqa: BLE001
                self.send(500, f"<h1>Error</h1><pre>SQL error: {type(e).__name__}: {e}</pre>")
        elif path == "/item":
            item_id = q.get("id", "1")
            try:
                con = sqlite3.connect(DB)
                row = con.execute("SELECT id,name,description FROM items WHERE id = " + item_id).fetchone()
                con.close()
                if row:
                    self.send(200, f"<h1>Item {row[0]}</h1><p>{row[1]}: {row[2]}</p>")
                else:
                    self.send(404, "<h1>No encontrado</h1>")
            except Exception as e:  # noqa: BLE001
                self.send(500, f"<h1>Error</h1><pre>SQL error: {type(e).__name__}: {e}</pre>")
        elif path == "/api/users":
            uid = q.get("id", "1")
            con = sqlite3.connect(DB)
            row = con.execute("SELECT id,username,email FROM users WHERE id = ?", (uid,)).fetchone()
            con.close()
            if not row:
                self.send(404, json.dumps({"error": "not found"}), "application/json")
                return
            origin = self.headers.get("Origin", "")
            headers = {"Access-Control-Allow-Origin": origin or "*",
                       "Access-Control-Allow-Credentials": "true"}
            self.send(200, json.dumps({"id": row[0], "username": row[1], "email": row[2],
                                       "phone": "555-010" + str(row[0])}), "application/json", headers)
        elif path == "/ping":
            host = q.get("host", "127.0.0.1")
            try:
                out = subprocess.run("echo " + host, shell=True, capture_output=True,
                                     text=True, timeout=5).stdout
            except Exception as e:  # noqa: BLE001
                out = str(e)
            self.send(200, f"<h1>Ping</h1><pre>{out}</pre>")
        elif path == "/fetch":
            url = q.get("url", "http://example.com")
            try:
                with urllib.request.urlopen(url, timeout=4) as r:
                    body = r.read(4000).decode("utf-8", "replace")
            except Exception as e:  # noqa: BLE001
                body = f"error: {e}"
            self.send(200, f"<h1>Fetch</h1><pre>{body}</pre>")
        elif path == "/file":
            name = q.get("path", "README.md")
            try:
                body = Path(name).read_text(encoding="utf-8", errors="replace")[:8000]
            except Exception as e:  # noqa: BLE001
                body = f"error: {e}"
            self.send(200, f"<h1>Archivo</h1><pre>{body}</pre>")
        elif path == "/login":
            self.send(200, LOGIN.format(msg=""))
        elif path == "/admin":
            self.send(200, "<h1>Admin panel</h1><p>User management</p><p>System settings</p>"
                           "<a href='/logout'>Logout</a>")
        elif path == "/.env":
            self.send(200, "SECRET_KEY=supersecreto\nDB_PASSWORD=hunter2\nAPI_KEY=demo\n", "text/plain")
        elif path == "/.git/HEAD":
            self.send(200, "ref: refs/heads/main\n", "text/plain")
        elif path == "/.git/config":
            self.send(200, "[core]\n\trepositoryformatversion = 0\n", "text/plain")
        elif path == "/robots.txt":
            self.send(200, "User-agent: *\nDisallow: /admin\nDisallow: /api/\n", "text/plain")
        elif path == "/sitemap.xml":
            self.send(200, "<?xml version='1.0'?><urlset><url><loc>http://127.0.0.1/search?q=alpha</loc></url></urlset>",
                      "application/xml")
        else:
            self.send(404, "<h1>404</h1>")

    def do_POST(self):
        p = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0") or 0)
        data = dict(urllib.parse.parse_qsl(self.rfile.read(length).decode("utf-8", "replace")))
        if p.path == "/login":
            user, pwd = data.get("username", ""), data.get("password", "")
            try:
                con = sqlite3.connect(DB)
                row = con.execute(
                    "SELECT id,username FROM users WHERE username='" + user +
                    "' AND password='" + pwd + "'").fetchone()
                con.close()
                if row:
                    self.send(200, "<h1>Welcome</h1><p>Dashboard</p><a href='/logout'>Logout</a>",
                              headers={"Set-Cookie": "auth=ok; Path=/; HttpOnly"})
                else:
                    self.send(200, LOGIN.format(msg="Invalid credentials"))
            except Exception as e:  # noqa: BLE001
                self.send(500, f"<h1>Error</h1><pre>SQL error: {type(e).__name__}: {e}</pre>")
        else:
            self.send(404, "<h1>404</h1>")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    init_db()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"Vuln lab en http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()
