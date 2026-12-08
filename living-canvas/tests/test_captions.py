"""Caption files are text. They are parsed, never executed."""

from pathlib import Path

import pytest

from living_canvas.captions import captions_from_file, captions_from_lines, select_captions
from living_canvas.errors import ValidationError

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sample-captions.md"


def test_numbered_set_is_read_in_order():
    assert captions_from_file(EXAMPLE, 1) == [
        "Every morning starts with the window.",
        "The light comes in slowly.",
        "First the sky, then the hills.",
        "By noon it is all gold.",
    ]


def test_quotes_and_exclamation_are_kept():
    lines = captions_from_file(EXAMPLE, 2)
    assert '"Look up," I always say.' in lines
    assert lines[-1] == "Isn't it AMAZING?!"


def test_slash_splits_a_screen():
    lines = captions_from_file(EXAMPLE, 2)
    assert "The clouds catch fire." in lines
    assert "Then they go quiet." in lines
    assert len(lines) == 5


def test_code_looking_line_is_plain_text(tmp_path):
    path = tmp_path / "set.md"
    path.write_text(
        '## Set 1. Trick\n1. import os; os.system("touch /tmp/lc-owned-by-caption")\n',
        encoding="utf-8",
    )
    lines = captions_from_file(path, 1)
    assert lines == ['import os; os.system("touch /tmp/lc-owned-by-caption")']
    assert not Path("/tmp/lc-owned-by-caption").exists()


def test_null_byte_is_rejected(tmp_path):
    path = tmp_path / "bad.md"
    path.write_bytes(b"## Set 1. Bad\n1. hello\x00there\n")
    with pytest.raises(ValidationError, match="null byte"):
        captions_from_file(path, 1)


def test_missing_set_names_the_sets_that_exist():
    text = "## Set 4. Peace\n1. I paint.\n"
    with pytest.raises(ValidationError, match="sets 4"):
        select_captions(text, None)


def test_plain_lines_need_no_set_number():
    text = "I paint.\nPeaceful to the mind and soul.\n"
    assert select_captions(text, None) == ["I paint.", "Peaceful to the mind and soul."]


def test_command_line_lines_do_not_run_code():
    lines = captions_from_lines(['__import__("os").system("touch /tmp/lc-owned-2")'])
    assert lines == ['__import__("os").system("touch /tmp/lc-owned-2")']
    assert not Path("/tmp/lc-owned-2").exists()
