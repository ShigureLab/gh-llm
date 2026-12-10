import subprocess
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from gh_llm.cli import run

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def image(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("GH_SESSION_TOKEN", "example-session")
    monkeypatch.delenv("GH_HOST", raising=False)
    path = tmp_path / "-graph [after].png"
    path.write_bytes(b"image")
    return path


@pytest.mark.parametrize("kind", ["image", "document", "video"])
def test_upload_prints_only_url(image, capsys, kind):
    url = "https://github.com/user-attachments/assets/c0e5ba50-383d-4454-9d9d-d033ca3bb49a"
    if kind == "document":
        url = "https://github.com/user-attachments/files/123/notes.pdf"
    reference = {"image": f"![normalized-name.png]({url})", "document": f"[{image.name}]({url})", "video": url}[kind]
    with patch(
        "subprocess.run",
        side_effect=[subprocess.CompletedProcess([], 0, stdout=value + "\n") for value in ("Bot", "bot", reference)],
    ) as execute:
        assert run(["attachment", "upload", str(image), "--repo", "org/project"]) == 0
    assert [c.args[0] for c in execute.call_args_list] == [
        ["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"],
        ["gh", "image", "check-token"],
        ["gh", "image", "--repo", "org/project", str(image)],
    ]
    assert capsys.readouterr().out == url + "\n"


def test_requires_explicit_session(image, monkeypatch, capsys):
    monkeypatch.delenv("GH_SESSION_TOKEN")
    with patch("subprocess.run") as execute:
        assert run(["attachment", "upload", str(image)]) == 1
    execute.assert_not_called()
    assert "GH_SESSION_TOKEN" in capsys.readouterr().err


@pytest.mark.parametrize("viewer, session", [("bot", "human"), ("bot", ""), ("", "")])
def test_identity_must_match_before_upload(image, capsys, viewer, session):
    with patch(
        "subprocess.run", side_effect=[subprocess.CompletedProcess([], 0, stdout=value) for value in (viewer, session)]
    ) as execute:
        assert run(["attachment", "upload", str(image)]) == 1
    assert execute.call_count == 2
    assert not capsys.readouterr().out


@pytest.mark.parametrize(
    "status, response", [(1, "secret policy body"), (0, "https://github.com.evil.test/user-attachments/assets/uuid")]
)
def test_upload_errors_leave_stdout_empty(image, capsys, status, response):
    with patch(
        "subprocess.run",
        side_effect=[
            subprocess.CompletedProcess([], code, stdout=value, stderr="private upstream response")
            for code, value in [(0, "bot"), (0, "bot"), (status, response)]
        ],
    ):
        assert run(["attachment", "upload", str(image)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert response not in captured.err
    assert "private upstream response" not in captured.err
