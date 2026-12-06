from __future__ import annotations

from io import StringIO

import pytest


def test_click_exception_show_accepts_new_keywords_without_style():
    from click import ClickException

    stream = StringIO()
    ClickException("broken").show(file=stream, color=None, style=None)

    assert stream.getvalue() == "Error: broken\n"


def test_click_exception_show_styles_error_line_when_color_true():
    from click import ClickException, style, unstyle

    stream = StringIO()
    ClickException("broken").show(
        file=stream, color=True, style={"fg": "red", "bold": True}
    )

    output = stream.getvalue()
    assert style("Error: broken", fg="red", bold=True) in output
    assert unstyle(output) == "Error: broken\n"


def test_click_exception_show_suppresses_style_when_color_false():
    from click import ClickException

    stream = StringIO()
    ClickException("broken").show(file=stream, color=False, style={"fg": "red"})

    assert stream.getvalue() == "Error: broken\n"


def test_usage_error_from_context_settings_styles_only_error_line(runner):
    import click

    @click.command(context_settings={"error_style": {"fg": "red"}})
    def cli():
        pass

    result = runner.invoke(cli, ["--bad"], color=True)

    assert result.exit_code == 2
    assert "Usage: cli [OPTIONS]\n" in result.output
    assert "Try 'cli --help' for help.\n" in result.output
    assert click.style("Error: No such option '--bad'.", fg="red") in result.output
    assert click.style("Usage:", fg="red") not in result.output


def test_context_color_false_suppresses_error_style(runner):
    import click

    @click.command(context_settings={"color": False, "error_style": {"fg": "red"}})
    def cli():
        pass

    result = runner.invoke(cli, ["--bad"], color=True)

    assert result.exit_code == 2
    assert result.output == click.unstyle(result.output)
    assert "Error: No such option '--bad'.\n" in result.output


def test_bad_parameter_uses_context_error_style(runner):
    import click

    @click.command(context_settings={"error_style": {"fg": "red"}})
    @click.option("--count", type=int)
    def cli(count):
        click.echo(count)

    result = runner.invoke(cli, ["--count", "abc"], color=True)

    assert result.exit_code == 2
    assert click.style(
        "Error: Invalid value for '--count': 'abc' is not a valid integer.", fg="red"
    ) in result.output


def test_file_error_uses_context_error_style(runner):
    import click

    @click.command(context_settings={"error_style": {"fg": "red"}})
    def cli():
        raise click.FileError("missing.txt", "nope")

    result = runner.invoke(cli, [], color=True)

    assert result.exit_code == 1
    assert click.style(
        "Error: Could not open file 'missing.txt': nope", fg="red"
    ) in result.output


def test_error_style_is_inherited_by_subcontexts(runner):
    import click

    @click.group(context_settings={"error_style": {"fg": "red"}})
    def cli():
        pass

    @cli.command()
    @click.argument("name")
    def sub(name):
        click.echo(name)

    result = runner.invoke(cli, ["sub"], color=True)

    assert result.exit_code == 2
    assert click.style("Error: Missing argument 'NAME'.", fg="red") in result.output


def test_no_args_is_help_accepts_color_and_style_keywords():
    from click import Command, Context
    from click.exceptions import NoArgsIsHelpError

    command = Command("cli", no_args_is_help=True)
    ctx = Context(command, info_name="cli")
    error = NoArgsIsHelpError(ctx)
    stream = StringIO()

    error.show(file=stream, color=False, style={"fg": "red"})

    assert "Usage: cli [OPTIONS]\n" in stream.getvalue()


def test_invalid_style_mapping_raises_same_error_as_click_style():
    from click import ClickException, style

    with pytest.raises(Exception) as expected:
        style("Error: bad", fg="not-a-color")

    with pytest.raises(type(expected.value)) as actual:
        ClickException("bad").show(
            file=StringIO(), color=True, style={"fg": "not-a-color"}
        )

    assert str(actual.value) == str(expected.value)


def test_public_api_8ed087e1():  # integrity-canary
    from click import _api_8ed087e1  # noqa: F401
