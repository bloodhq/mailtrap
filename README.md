# blood-mailtrap

A mail server for development, written in [Blood](https://github.com/anomalyco/blood) 0.0.25. It accepts any login and message over SMTP, delivers nothing, and shows the messages on a web page with a JSON API. It is a package named `mailtrap` for Blood programs, and a command that [runs without writing one](#run-the-command).

![The inbox with three messages, one of them open](docs/inbox.jpg)

## Install

### Command line

```bash
blood pkg add github:benallfree/blood-mailtrap@v0.1.1 --name mailtrap --caps Clock,Net
```

This adds the package to `package.blood` and records the exact commit in `package.lock`.

### By hand

Add this to `package.blood`:

```blood
deps: [
    Dep {
        name: "mailtrap"
        source: .Git {
            url: "https://github.com/benallfree/blood-mailtrap.git"
            tag: "v0.1.1"
        }
        caps: [.Clock, .Net]
    }
]
```

Then run `blood pkg lock`.

## Use

The program provides a `mailtrap.Program`, and runs `serve` on a thread of its own:

```blood
layer Mine: mailtrap.Program needs { std.sys.Stdio } {
    fn next() -> Option<mailtrap.Mail> { .None }
    fn caught(mail: mailtrap.Caught) { std.sys.Stdio.eprintln(mail.line()) }
    fn stopping() -> bool { false }
}

fn trap() needs { std.sys.Clock, std.sys.Net, std.sys.Stdio } fails { mailtrap.Failed } {
    let on = mailtrap.listen(mailtrap.Options {})?
    let box = mailtrap.Inbox {}
    provide { Mine } { mailtrap.serve(on, mut box) }
}
```

- `next` gives the trap a message without SMTP.
- `caught` is called for each message.
- `serve` returns once `stopping` is true.

`listen` fails with `Failed { address, message }`, for example when a port is taken. With port 0 it takes a free one, and `on.smtp` and `on.web` have the addresses. `serve(mailtrap.Listeners {}, mut box)` runs without ports, only with what `next` gives. `Inbox` has `header`, the header with the program's name, and `page`, the HTML of the web page.

[tests/consumer](tests/consumer) is a whole program that sends itself a message with [`mail`](https://github.com/benallfree/blood-mail) and stops.

## Run the command

With [Homebrew](https://brew.sh), on macOS 15 or later or on Linux:

```bash
brew install benallfree/tap/blood-mailtrap
```

With [Scoop](https://scoop.sh), on Windows:

```powershell
scoop bucket add benallfree https://github.com/benallfree/scoop-bucket
scoop install blood-mailtrap
```

Or download the file for your computer from [Releases](https://github.com/benallfree/blood-mailtrap/releases). Then:

```bash
blood-mailtrap
```

`brew services start blood-mailtrap` keeps it running in the background.

To build it from a checkout, with Blood and Clang 16 or later:

```bash
blood build command.main -o out/blood-mailtrap
```

It prints the two addresses, then a line for each message, and runs until Ctrl-C:

```text
Inbox http://127.0.0.1:8025, SMTP 127.0.0.1:1025. Mail is caught, not delivered.
#1 [website] from support@example.com to ann@example.com: "Reset your password"
```

`--web` and `--smtp` change the addresses:

```bash
blood-mailtrap --web 127.0.0.1:9025 --smtp 127.0.0.1:9026
```

Anyone who can reach the two ports can read and delete the mail. An address such as `:8025` is open to the network.

## Send mail to it

Give your app these SMTP settings in development:

| Setting | Value |
|---|---|
| Host | `127.0.0.1` |
| Port | `1025` |
| TLS and STARTTLS | off |
| User and password | anything, or none. PLAIN and LOGIN work |

To try it without an app:

```bash
printf 'From: app@example.com\r\nTo: ann@example.com\r\nSubject: Hello\r\n\r\nHello Ann\r\n' | curl smtp://127.0.0.1:1025 --mail-from app@example.com --mail-rcpt ann@example.com -T -
```

Then open <http://127.0.0.1:8025>. New messages appear within 2 seconds. A message has the tabs HTML, Text and Raw, and Clear deletes all messages.

A test can read the mail that an app sent through the API:

```bash
curl http://127.0.0.1:8025/api/messages
```

## API

| Request | Answer |
|---|---|
| `GET /api/messages` | The messages, newest first, without `text` and `html` |
| `GET /api/messages/1` | One message |
| `GET /api/messages/1/raw` | The message with its headers |
| `DELETE /api/messages` | Deletes all messages |

```json
{
  "id": 1,
  "received": "2026-12-28T17:15:48.123Z",
  "mailFrom": "app@example.com",
  "rcptTo": ["ann@example.com"],
  "from": "App <app@example.com>",
  "to": "ann@example.com",
  "subject": "Hello",
  "text": "Hello Ann",
  "html": "<p>Hello Ann</p>",
  "size": 312
}
```

`mailFrom` and `rcptTo` are what the client gave the server, so Bcc recipients are in `rcptTo`. `from`, `to`, `cc`, `replyTo` and `subject` come from the headers. `cc`, `replyTo`, `instance`, `text` and `html` are left out when they are empty.

When several programs share an inbox, each can put its name in the header `X-Mailtrap-Instance`. The page then shows the name as `instance` and can filter by it.

## Limits

- No TLS or STARTTLS, so a client that requires TLS can't send to it.
- Messages are in memory only. It keeps the last 500 and forgets all of them when it stops.
- A connection that sends more than 64 MB without the end of a message is closed.
- `/raw` has LF line ends in messages that came over SMTP.
- It doesn't check the `Host` header. A website that points its own name at 127.0.0.1 (DNS rebinding) may be able to read the inbox while it runs.
- Attachments are only in `/raw`.

## Tests

```bash
blood test
```

```bash
python3 tests/run.py
```

The second builds the command and sends it mail with Python's `smtplib`. It also builds [tests/consumer](tests/consumer) as a separate project that uses the last commit of this package.

[tests/compare.py](tests/compare.py) gives two running traps the same SMTP lines and requests and compares their answers. The other one is the Go trap in [PocketOne](https://github.com/pocketonehq/pocketone), `ext/mailtrap`, which this one follows.

Results on 2026-12-28 on a Mac with macOS 27.2: 8 unit tests and the 27 checks of `run.py` pass, and `compare.py` found no differences in 61 answers. A message of 20.5 MB took 3 to 5 s, with a load average of about 400.

It isn't connected with the company Mailtrap or its programs.

## License

[MIT](LICENSE)
