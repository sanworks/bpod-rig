import logging
from io import StringIO

import pytest
from rich.console import Console
from rich.errors import StyleSyntaxError
from rich.text import Text

from bpod_rig.cli import formatting
from bpod_rig.cli.formatting import MsgType, format_str, rprintf


class TestFormatStrValidArguments:
    def test_plain_message_without_formatting(self) -> None:
        assert format_str("hello world") == "hello world"

    @pytest.mark.parametrize(
        ("color", "expected"),
        [
            ("blue", "[blue]hello[/blue]"),
            ("red", "[red]hello[/red]"),
            ("bold red", "[bold red]hello[/bold red]"),
            ("dim", "[dim]hello[/dim]"),
            ("#ff0000", "[#ff0000]hello[/#ff0000]"),
            ("red on white", "[red on white]hello[/red on white]"),
            ("  green  ", "[green]hello[/green]"),
        ],
    )
    def test_color_and_style_formatting(self, color: str, expected: str) -> None:
        assert format_str("hello", color=color) == expected

    @pytest.mark.parametrize(
        ("msg_type", "expected"),
        [
            (MsgType.ERROR, "[red]✖ test[/red]"),
            (MsgType.WARNING, "[yellow]! test[/yellow]"),
            (MsgType.SUCCESS, "[green]✓ test[/green]"),
        ],
    )
    def test_msg_type_formatting(self, msg_type: MsgType, expected: str) -> None:
        assert format_str("test", msg_type=msg_type) == expected

    @pytest.mark.parametrize("color", ["blue", "bold magenta", "", "notacolor"])
    def test_msg_type_takes_priority_over_color_and_logs_warning(
        self, color: str, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING):
            result = format_str("done", color=color, msg_type=MsgType.SUCCESS)

        assert result == "[green]✓ done[/green]"
        assert "will take priority over `color`" in caplog.text


class TestFormatStrInvalidArguments:
    @pytest.mark.parametrize("bad_color", [123, ["red"]])
    def test_invalid_color_type_raises_type_error(self, bad_color: object) -> None:
        with pytest.raises(TypeError, match="argument color"):
            format_str("hello", color=bad_color)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_color", [123, ["red"]])
    def test_invalid_color_type_with_valid_msg_type_still_raises(
        self, bad_color: object
    ) -> None:
        with pytest.raises(TypeError, match="argument color"):
            format_str("hello", color=bad_color, msg_type=MsgType.ERROR)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_msg_type", ["error", 1])
    def test_invalid_msg_type_raises_type_error(self, bad_msg_type: object) -> None:
        with pytest.raises(TypeError, match="argument msg_type"):
            format_str("hello", msg_type=bad_msg_type)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_msg_type", ["SUCCESS", 0])
    def test_invalid_msg_type_with_valid_color_still_raises(
        self, bad_msg_type: object
    ) -> None:
        with pytest.raises(TypeError, match="argument msg_type"):
            format_str("hello", color="green", msg_type=bad_msg_type)  # type: ignore[arg-type]

    def test_both_invalid_types_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="argument color"):
            format_str("hello", color=123, msg_type="ERROR")  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "bad_style",
        ["", "   ", "\t\n", "orange", "notacolor", "bold notacolor"],
    )
    def test_invalid_color_or_style_string_raises_style_syntax_error(
        self, bad_style: str
    ) -> None:
        with pytest.raises(StyleSyntaxError):
            format_str("hello", color=bad_style)


class TestFormatStrEscaping:
    @pytest.mark.parametrize(
        ("raw_msg", "expected_escaped"),
        [
            ("continue? [y/n]", r"continue? \[y/n]"),
            ("[red]nested[/red]", r"\[red]nested\[/red]"),
            ("early close [/red] here", r"early close \[/red] here"),
            (r"trailing backslash\[tag]", r"trailing backslash\\\[tag]"),
            ("dict {key: value}", "dict {key: value}"),
        ],
    )
    def test_special_characters_escaped_across_modes(
        self, raw_msg: str, expected_escaped: str
    ) -> None:
        assert format_str(raw_msg) == expected_escaped
        assert format_str(raw_msg, color="cyan") == f"[cyan]{expected_escaped}[/cyan]"
        assert (
            format_str(raw_msg, msg_type=MsgType.ERROR)
            == f"[red]✖ {expected_escaped}[/red]"
        )


class TestRprintf:
    def test_rprintf_outputs_plain_and_escaped_text(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rprintf("confirm [y/n] and [/red]")
        captured = capsys.readouterr()
        assert captured.out.strip() == "confirm [y/n] and [/red]"

    @pytest.mark.parametrize(
        ("color", "msg_type", "expected_text"),
        [
            ("blue", None, "status [ok]"),
            ("bold red", None, "status [ok]"),
            (None, MsgType.ERROR, "✖ status [ok]"),
            (None, MsgType.WARNING, "! status [ok]"),
            (None, MsgType.SUCCESS, "✓ status [ok]"),
        ],
    )
    def test_rprintf_renders_formatted_output_without_raw_tags(
        self,
        color: str | None,
        msg_type: MsgType | None,
        expected_text: str,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        rprintf("status [ok]", color=color, msg_type=msg_type)
        captured = capsys.readouterr()
        assert captured.out.strip() == expected_text
        assert "[red]" not in captured.out
        assert "[/red]" not in captured.out
        assert "[blue]" not in captured.out

    @pytest.mark.parametrize(
        ("color", "msg_type", "expected_ansi", "expected_text"),
        [
            ("red", None, "\x1b[31m", "hello [b]world[/b]"),
            ("bold blue", None, "\x1b[1;34m", "hello [b]world[/b]"),
            (None, MsgType.ERROR, "\x1b[31m", "✖ hello [b]world[/b]"),
            (None, MsgType.WARNING, "\x1b[33m", "! hello [b]world[/b]"),
            (None, MsgType.SUCCESS, "\x1b[32m", "✓ hello [b]world[/b]"),
        ],
    )
    def test_rprintf_applies_ansi_styling_and_preserves_escaped_text(
        self,
        color: str | None,
        msg_type: MsgType | None,
        expected_ansi: str,
        expected_text: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        buf = StringIO()
        console = Console(file=buf, force_terminal=True, color_system="standard")
        monkeypatch.setattr(formatting, "rprint", console.print)

        rprintf("hello [b]world[/b]", color=color, msg_type=msg_type)
        rendered = buf.getvalue()

        assert expected_ansi in rendered
        assert "\x1b[0m" in rendered
        assert Text.from_ansi(rendered).plain.strip() == expected_text

    def test_rprintf_forwards_errors_from_format_str(self) -> None:
        with pytest.raises(StyleSyntaxError):
            rprintf("hello", color="notacolor")

        with pytest.raises(TypeError, match="argument msg_type"):
            rprintf("hello", msg_type="ERROR")  # type: ignore[arg-type]
