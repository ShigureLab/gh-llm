"""Upload a GitHub.com attachment for reuse in an issue, PR, or comment."""

import os
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from gh_llm.environment import resolve_target_host

if TYPE_CHECKING:
    from argparse import Namespace
    from typing import Any


def register_attachment_parser(subparsers: Any) -> None:
    group = subparsers.add_parser("attachment", help="manage GitHub attachments")
    commands = group.add_subparsers(required=True)
    upload = commands.add_parser("upload", help="upload one file using a GitHub web session and print its URL")
    upload.add_argument("file", type=Path, help="local file to upload")
    upload.add_argument("--repo", metavar="OWNER/REPO", help="target repository (defaults to the origin remote)")
    upload.set_defaults(handler=cmd_upload)


def _gh(args: list[str], *, failure: str, timeout: int = 30) -> str:
    try:
        result = subprocess.run(["gh", *args], capture_output=True, text=True, check=False, timeout=timeout)
    except FileNotFoundError as exc:
        raise RuntimeError("install GitHub CLI and the gh-image extension") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{failure} (timed out)") from exc
    if result.returncode:
        # The uploader may include policy responses or signed storage URLs in diagnostics.
        raise RuntimeError(failure)
    return result.stdout.strip()


def cmd_upload(args: Namespace) -> int:
    path: Path = args.file.absolute()
    if not path.is_file():
        raise ValueError(f"file does not exist or is not a regular file: {path}")
    if resolve_target_host().lower() != "github.com":
        raise ValueError("web attachment upload supports github.com only")
    if args.repo is not None and not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo, flags=re.ASCII):
        raise ValueError("--repo must be OWNER/REPO")
    if not os.environ.get("GH_SESSION_TOKEN", "").strip():
        raise ValueError("set GH_SESSION_TOKEN to the uploader account's GitHub web session")
    viewer = _gh(
        ["api", "--hostname", "github.com", "user", "--jq", ".login"], failure="could not identify the gh user"
    )
    session = _gh(["image", "check-token"], failure="check the gh-image installation and renew the GitHub web session")
    if not viewer or session.casefold() != viewer.casefold():
        raise ValueError("the GitHub web session must belong to the active gh user")

    repo_args = ["--repo", args.repo] if args.repo else []
    reference = _gh(
        ["image", *repo_args, str(path)],
        failure="GitHub attachment upload failed; check repository access, file type and size",
        timeout=180,
    )
    # gh-image prints a Markdown link for images/documents and a bare URL for video.
    # GitHub may normalize the filename it returns in the Markdown label.
    link = re.fullmatch(r"!?\[.*\]\((https://github\.com/user-attachments/[^\s]+)\)", reference, flags=re.DOTALL)
    url = link[1] if link else reference
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "github.com"
        or not parsed.path.startswith(("/user-attachments/assets/", "/user-attachments/files/"))
        or parsed.query
        or parsed.fragment
        or any(c.isspace() for c in url)
    ):
        raise ValueError("gh-image returned an unexpected attachment URL")
    print(url)
    return 0
