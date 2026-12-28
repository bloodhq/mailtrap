#!/usr/bin/env python3
"""Gives two running mail traps the same SMTP lines and requests, and prints where their answers differ. For comparing with
the trap in PocketOne, written in Go, which this one follows. Both have to be empty and new.

  python3 tests/compare.py WEB SMTP WEB SMTP     (four ports on 127.0.0.1)
"""
import http.client, json, socket, sys

ports = [int(p) for p in sys.argv[1:5]]
traps = [ports[:2], ports[2:]]
checks = wrong = 0


def same(what, got):
    global checks, wrong
    checks += 1
    if got[0] == got[1]: return
    wrong += 1
    print(f"DIFFERS {what}\n  {got[0]!r}\n  {got[1]!r}", flush=True)


def ask(web, method, path):
    c = http.client.HTTPConnection("127.0.0.1", web, timeout=20)
    c.request(method, path)
    r = c.getresponse()
    body, kind = r.read(), r.getheader("content-type")
    if kind == "application/json":
        rows = json.loads(body) if body else []
        for m in rows if isinstance(rows, list) else [rows]: m["received"] = "T" if m.get("received") else None
        body = json.dumps(rows)
    c.close()
    return r.status, [r.getheader(h) for h in ("content-type", "content-disposition", "allow", "x-content-type-options")], body


def talk(smtp, steps):
    """Sends each step when the one before it was answered."""
    c = socket.create_connection(("127.0.0.1", smtp), timeout=20)
    f = c.makefile("rb")
    out = []
    def answer():
        while True:
            line = f.readline()
            out.append(line)
            if line[3:4] != b"-": return
    answer()
    for s in steps: c.sendall(s); answer()
    c.close()
    return out


LINES = [[s.encode() + b"\r\n" for s in t] for t in (
    ["EHLO x", "AUTH PLAIN AGEAYg==", "NOOP", "RSET", "VRFY a", "", "HELP", "QUIT"],
    ["helo x", "auth login", "YQ==", "Yg==", "AUTH PLAIN", "AGEAYg==", "DATA", "MAIL FROM:<a@x.com>", "DATA", "RSET", "quit"],
)]
HEAD = "From: S <s@x.com>\r\nTo: r@x.com\r\n"
MESSAGES = {
    "plain": HEAD + "Subject: one\r\n\r\nbody\r\n..dot\r\n",
    "encoded headers": "From: =?utf-8?q?J=C3=B6rg?= <a@x.com>\r\nCc: =?iso-8859-1?Q?Andr=E9?= <c@x.com>, d@x.com\r\nReply-To: r@x.com\r\nSubject: =?utf-8?b?w6k=?=\r\n =?utf-8?Q?_=C3=A9?= end\r\n\r\nx\r\n",
    "an unknown charset": HEAD + "Subject: =?koi8-r?q?=C1?= x\r\n\r\nx\r\n",
    "a broken word": HEAD + "Subject: a =?utf-8?q?b c\r\n\r\nx\r\n",
    "an instance": HEAD + "X-Mailtrap-Instance: blog\r\nX-Pocker-Instance: blog\r\nSubject: i\r\n\r\nx\r\n",
    "multipart": HEAD + "Subject: m\r\nContent-Type: multipart/mixed; boundary=\"B\"\r\n\r\nbefore\r\n--B\r\nContent-Type: text/plain\r\nContent-Disposition: attachment; filename=a.txt\r\n\r\nno\r\n--B\r\nContent-Type: multipart/alternative; boundary=C\r\n\r\n--C\r\nContent-Type: text/plain\r\nContent-Transfer-Encoding: base64\r\n\r\naGVs\r\nbG8=\r\n--C\r\nContent-Type: text/html; charset=UTF-8\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n<b>=C3=A9 =3D</b>=\r\n!\r\n--C--\r\n--B--\r\nafter\r\n",
    "only HTML": HEAD + "Subject: h\r\nContent-Type: text/html\r\n\r\n<p>x & y</p>\r\n",
    "a part without headers": HEAD + "Subject: n\r\nContent-Type: multipart/mixed; boundary=B\r\n\r\n--B\r\n\r\nbare\r\n--B--\r\n",
    "no end of the parts": HEAD + "Subject: e\r\nContent-Type: multipart/mixed; boundary=B\r\n\r\n--B\r\nContent-Type: text/plain\r\n\r\ncut\r\n",
    "no headers": "just text\r\n",
    "no body": "Subject: b\r\n\r\n",
    "nothing": "",
    "other letters": HEAD + "Subject: Grüße 你好\r\n\r\nsó 🎉\r\n",
    "special characters": HEAD + "Subject: \"a\" <b> & \\ \t c\r\n\r\n\x01\x7f\r\n",
    "another type": HEAD + "Subject: j\r\nContent-Type: application/json\r\n\r\n{}\r\n",
}
FROM = ["MAIL FROM:<a@x.com> SIZE=1", "MAIL FROM:<>", "MAIL FROM: plain@x.com ", "mail from:<a@x.com>"]
for t in LINES: same(f"SMTP {t[0]}", [talk(s, t) for _, s in traps])
for i, (name, m) in enumerate(MESSAGES.items()):
    steps = [f"{FROM[i % 4]}\r\n".encode(), b"RCPT TO:<r1@x.com>\r\n", b"RCPT TO: r2@x.com\r\n", b"DATA\r\n", m.encode() + b".\r\n", b"QUIT\r\n"]
    same(f"SMTP {name}", [talk(s, steps) for _, s in traps])
    for path in (f"/api/messages/{i + 1}", f"/api/messages/{i + 1}/raw"): same(f"{name} {path}", [ask(w, "GET", path) for w, _ in traps])
for method, path in (("GET", "/api/messages"), ("HEAD", "/api/messages/1"), ("GET", "/api/messages/99"), ("GET", "/api/messages/x"), ("GET", "/api/messages/"), ("GET", "/api/messages/1/x"), ("GET", "/nothing"), ("POST", "/api/messages"), ("PUT", "/"), ("DELETE", "/api/messages/1"), ("OPTIONS", "/api/messages"), ("GET", "/api/messages?x=1"), ("DELETE", "/api/messages"), ("GET", "/api/messages")):
    same(f"{method} {path}", [ask(w, method, path) for w, _ in traps])
print(f"{checks} compared, {wrong} different")
sys.exit(wrong > 0)
