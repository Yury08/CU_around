"""Create the local Compose environment once, without printing secrets."""

import os
import secrets
from pathlib import Path


def main() -> None:
    template = Path(".env.example").read_text()
    contents = template.replace(
        "POSTGRES_PASSWORD=\n", f"POSTGRES_PASSWORD={secrets.token_hex(24)}\n"
    )
    try:
        fd = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return
    with os.fdopen(fd, "w") as env:
        env.write(contents)


if __name__ == "__main__":
    main()
