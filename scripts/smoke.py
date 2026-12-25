"""Check the running local Compose project. Never send or retrieve messages."""

import json
import smtplib
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

http = build_opener(ProxyHandler({}))


def port(service: str, internal: int) -> int:
    result = subprocess.check_output(
        ["docker", "compose", "port", service, str(internal)], text=True
    ).strip()
    host, number = result.rsplit(":", 1)
    if host != "127.0.0.1":
        raise RuntimeError(f"{service} must be bound to loopback")
    return int(number)


def get(base: str, path: str, expected: int = 200) -> bytes:
    try:
        response = http.open(base + path, timeout=5)
    except HTTPError as exc:
        response = exc
    with response:
        if response.status != expected:
            raise RuntimeError(f"{path} returned {response.status}, expected {expected}")
        if path == "/health" and response.headers.get("Cache-Control") != "no-store":
            raise RuntimeError("Missing Cache-Control: no-store")
        return response.read()


def check_health(api: str, web: str, unavailable: bool) -> None:
    code, status = (503, "unavailable") if unavailable else (200, "ok")
    for base in (api, web):
        if json.loads(get(base, "/health", code)) != {"status": status}:
            raise RuntimeError("Unexpected health response")


def main() -> None:
    web = f"http://127.0.0.1:{port('web', 8080)}"
    api = f"http://127.0.0.1:{port('api', 8000)}"
    mail = f"http://127.0.0.1:{port('mailpit', 8025)}"
    smtp = port("mailpit", 1025)
    deadline = time.monotonic() + 30
    while True:
        try:
            check_health(api, web, "--unavailable" in sys.argv)
            get(mail, "/readyz")
            with smtplib.SMTP("127.0.0.1", smtp, timeout=4) as client:
                if client.noop()[0] != 250:
                    raise RuntimeError("Mailpit NOOP failed")
            break
        except (URLError, OSError, RuntimeError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)

    if b'id="root"' not in get(web, "/"):
        raise RuntimeError("React entry point is missing")
    print(f"Web {web} | API {api} | Mailpit {mail} | SMTP NOOP OK")


if __name__ == "__main__":
    main()
