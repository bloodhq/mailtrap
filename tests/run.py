#!/usr/bin/env python3
"""Builds the command and sends it mail with Python's smtplib, then builds tests/consumer as a separate project that uses
the last commit of this package by address. The second part doesn't see uncommitted changes, and fetches the package `mail`
from GitHub.

It needs Python 3.8, git, and Blood at ~/.blood/bin/blood or in $BLOOD.

  python3 tests/run.py [command] [consumer] [--program FILE] [--url URL]

`--program` tests a file that is built already.
"""
import argparse, concurrent.futures, http.client, json, os, re, shutil, smtplib, socket, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BLOOD = os.environ.get("BLOOD") or os.path.expanduser("~/.blood/bin/blood")
wrong = checks = 0


def same(what, got, wanted):
    global wrong, checks
    checks += 1
    if got == wanted: return
    wrong += 1
    print(f"WRONG {what}\n  got    {got!r}\n  wanted {wanted!r}", flush=True)


def step(what, args, cwd, env={}):
    print(f"{time.strftime('%T')} {what}", flush=True)
    r = subprocess.run(args, cwd=cwd, env={**os.environ, **env}, capture_output=True, text=True, timeout=900)
    if r.returncode: sys.exit(f"{what} failed ({r.returncode})\n{r.stdout}\n{r.stderr}")
    return r.stdout


def command(root, program):
    if program: program = os.path.abspath(program)
    else:
        program = f"{root}/blood-mailtrap{'.exe' if os.name == 'nt' else ''}"
        step("build the command", [BLOOD, "build", "command.main", "-o", program], REPO)
    r = subprocess.run([program, "--nothing"], capture_output=True, text=True, timeout=20)
    same("an unknown option", (r.returncode, r.stderr), (2, "blood-mailtrap: can't use `--nothing`; see blood-mailtrap --help\n"))
    r = subprocess.run([program, "--help"], capture_output=True, text=True, timeout=20)
    same("help", (r.returncode, r.stdout.startswith("blood-mailtrap [--smtp ADDRESS]")), (0, True))
    r = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=20)
    same("the version", bool(re.fullmatch(r"blood-mailtrap \d+\.\d+\.\d+\n", r.stdout)), True)
    held = socket.create_server(("127.0.0.1", 0))
    taken = f"127.0.0.1:{held.getsockname()[1]}"
    r = subprocess.run([program, "--smtp", "127.0.0.1:0", "--web", taken], capture_output=True, text=True, timeout=20)
    same("a port that is taken", (r.returncode, r.stderr), (1, f"blood-mailtrap: {taken}: address already in use\n"))
    held.close()

    with open(f"{root}/said", "w") as out: p = subprocess.Popen([program, "--smtp", "127.0.0.1:0", "--web", "127.0.0.1:0"], stdout=out, stderr=out)
    said = lambda: open(f"{root}/said", encoding="utf-8").read()
    try:
        for _ in range(200):
            if "\n" in said() or p.poll() is not None: break
            time.sleep(0.1)
        found = re.match(r"Inbox http://127\.0\.0\.1:(\d+), SMTP 127\.0\.0\.1:(\d+)\. Mail is caught, not delivered\.\n$", said())
        if not found: sys.exit(f"the command didn't start: {said()!r}")
        talk(int(found[1]), int(found[2]))
        time.sleep(0.2)
        same("the printed lines", said().split("\n")[1:3], ["#1 from s@x.com to r1@x.com, r2@x.com: \"é\"", "#2 [blog] from s@x.com to r@x.com: \"Grüße\""])
        same("it still runs", p.poll(), None)
    finally: p.kill(); p.wait()


def talk(web, smtp):
    def ask(method, path):
        c = http.client.HTTPConnection("127.0.0.1", web, timeout=20)
        c.request(method, path)
        r = c.getresponse()
        text = r.read()
        c.close()
        return r.status, r.getheader("content-type"), text
    connect = lambda: smtplib.SMTP("127.0.0.1", smtp, timeout=60)

    same("the page", ask("GET", "/")[:2], (200, "text/html; charset=utf-8"))
    same("the page's end", ask("GET", "/")[2].endswith(b"</html>\n"), True)
    same("an empty inbox", ask("GET", "/api/messages"), (200, "application/json", b"[]\n"))
    with connect() as s:
        s.ehlo("x"); s.login("any", "thing")
        s.sendmail("s@x.com", ["r1@x.com", "r2@x.com"], "From: S <s@x.com>\r\nSubject: =?utf-8?q?=C3=A9?=\r\n\r\nbody\r\n.dot\r\n")
        s.user, s.password = "any", "thing"
        same("LOGIN", s.auth("LOGIN", s.auth_login)[0], 235)
        same("LOGIN without a first answer", s.auth("LOGIN", s.auth_login, initial_response_ok=False)[0], 235)
        from email.message import EmailMessage
        m = EmailMessage()
        m["From"], m["To"], m["Subject"], m["X-Mailtrap-Instance"] = "S <s@x.com>", "r@x.com", "Grüße", "blog"
        m.set_content("só\n"); m.add_alternative("<p>só</p>\n", subtype="html"); m.add_attachment(b"\0\1", maintype="application", subtype="octet-stream", filename="a.bin")
        s.send_message(m)
    got = json.loads(ask("GET", "/api/messages/1")[2])
    same("when it came", bool(re.match(r"20\d\d-\d\d-\d\dT[\d:.]+Z$", got.pop("received"))), True)
    same("the first message", got, {"id": 1, "mailFrom": "s@x.com", "rcptTo": ["r1@x.com", "r2@x.com"], "from": "S <s@x.com>", "to": "", "subject": "é", "text": "body\n.dot\n", "size": 57})
    same("as it came", ask("GET", "/api/messages/1/raw"), (200, "message/rfc822", b"From: S <s@x.com>\nSubject: =?utf-8?q?=C3=A9?=\n\nbody\n.dot\n"))
    got = json.loads(ask("GET", "/api/messages/2")[2])
    same("the second message", [got.get(k) for k in ("subject", "instance", "text", "html")], ["Grüße", "blog", "só\n", "<p>só</p>\n"])
    same("the list", [(m["id"], "text" in m, "html" in m) for m in json.loads(ask("GET", "/api/messages")[2])], [(2, False, False), (1, False, False)])
    same("HEAD", ask("HEAD", "/api/messages/1")[::2], (200, b""))
    same("a question mark", ask("GET", "/api/messages?x=1")[0], 200)
    for method, path, status in (("GET", "/api/messages/99", 404), ("GET", "/nothing", 404), ("POST", "/api/messages", 405), ("DELETE", "/api/messages/1", 405)): same(f"{method} {path}", ask(method, path)[0], status)

    # Clients that leave in the middle, and several at once.
    for start in (b"EHLO x\r\nMAIL FROM:<a@x.com>\r\nRCPT TO:<b@x.com>\r\nDATA\r\nSubject: half\r\n", b"GET / HTTP/1.1\r\n"):
        for port in (smtp, web):
            c = socket.create_connection(("127.0.0.1", port)); c.sendall(start); c.close()
    three = [connect() for _ in range(3)]
    for i, s in enumerate(three): s.sendmail("s@x.com", ["r@x.com"], f"Subject: {i}\r\n\r\nx\r\n")
    for s in three: s.quit()
    same("three at once", [m["subject"] for m in json.loads(ask("GET", "/api/messages")[2])], ["2", "1", "0", "Grüße", "é"])

    big = "Subject: big\r\n\r\n" + ("x" * 74 + "\r\n") * 270000
    began = time.time()
    with connect() as s: s.sendmail("s@x.com", ["r@x.com"], big)
    print(f"  a message of {len(big) / 1e6:.1f} MB took {time.time() - began:.2f} s", flush=True)
    same("a big message", ask("GET", "/api/messages/6/raw")[2] == big.replace("\r\n", "\n").encode(), True)
    same("DELETE", ask("DELETE", "/api/messages")[::2], (204, b""))
    same("an empty inbox again", ask("GET", "/api/messages")[2], b"[]\n")


def consumer(root, url):
    commit = step("find the commit", ["git", "rev-parse", "HEAD"], REPO).strip()
    project = f"{root}/consumer"
    shutil.copytree(f"{HERE}/consumer", project)
    manifest = open(f"{project}/package.blood").read().replace("URL", url).replace("COMMIT", commit)
    open(f"{project}/package.blood", "w").write(manifest)
    step(f"lock {commit[:7]} from {url}", [BLOOD, "pkg", "lock"], project)
    with concurrent.futures.ThreadPoolExecutor() as pool:
        both = [pool.submit(step, "check the consumer", [BLOOD, "check"], project), pool.submit(step, "build the consumer", [BLOOD, "build", "consumer.main", "-o", f"{root}/consume"], project)]
        for f in both: f.result()
    r = subprocess.run([f"{root}/consume"], capture_output=True, text=True, timeout=60)
    same("the consumer", (r.returncode, r.stdout, r.stderr), (0, "#1 [consumer] from app@example.com to ann@example.com: \"Direct\" by_smtp=false\n#2 from app@example.com to bob@example.com: \"Grüße\" by_smtp=true\n", ""))


a = argparse.ArgumentParser()
a.add_argument("parts", nargs="*")
a.add_argument("--program")
a.add_argument("--url", default=f"file://{REPO}")
a = a.parse_args()
with tempfile.TemporaryDirectory(prefix="mailtrap-") as root:
    if not a.parts or "command" in a.parts: command(root, a.program)
    if not a.parts or "consumer" in a.parts: consumer(root, a.url)
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong > 0)
