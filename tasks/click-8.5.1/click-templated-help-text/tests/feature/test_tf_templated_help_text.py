from __future__ import annotations


def test_command_help_template_builtins_in_help_and_epilog(runner):
    from click import Command

    cli = Command(
        "cli",
        help="Run %(prog)s as %(info_name)s.",
        epilog="Examples: %(command_path)s --help",
        help_template=True,
    )

    result = runner.invoke(cli, ["--help"], prog_name="python -m pkg")

    assert result.exit_code == 0
    assert "Run python -m pkg as python -m pkg." in result.output
    assert "Examples: python -m pkg --help" in result.output


def test_command_decorator_subcommand_uses_command_path(runner):
    import click

    @click.group()
    def cli():
        pass

    @cli.command(help="Example: %(command_path)s --help", help_template=True)
    def run():
        pass

    result = runner.invoke(cli, ["run", "--help"], prog_name="tool")

    assert result.exit_code == 0
    assert "Example: tool run --help" in result.output


def test_help_template_vars_mapping_overrides_builtin_values(runner):
    from click import Command

    cli = Command(
        "cli",
        help="Use %(prog)s %(thing)s.",
        help_template=True,
        help_template_vars={"prog": "OVERRIDE", "thing": "VALUE"},
    )

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "Use OVERRIDE VALUE." in result.output


def test_help_template_vars_callable_called_once_per_help_render(runner):
    from click import Command

    calls = []

    def vars_for_help(ctx):
        calls.append(ctx.command_path)
        return {"extra": len(calls)}

    cli = Command(
        "cli",
        help="H %(extra)s.",
        epilog="E %(extra)s.",
        help_template=True,
        help_template_vars=vars_for_help,
    )

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "H 1." in result.output
    assert "E 1." in result.output
    assert calls == ["cli"]


def test_literal_percent_is_escaped_when_help_template_enabled(runner):
    from click import Command

    cli = Command(
        "cli",
        help="Done 100%% for %(prog)s.",
        help_template=True,
    )

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "Done 100% for cli." in result.output


def test_help_template_false_preserves_percent_text(runner):
    from click import Command

    cli = Command(
        "cli",
        help="Keep %(prog)s and 100% done.",
        help_template=False,
    )

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "Keep %(prog)s and 100% done." in result.output


def test_missing_placeholder_reports_usage_error(runner):
    from click import Command

    cli = Command("cli", help="%(missing)s", help_template=True)

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 2
    assert "Error: Could not format help template: 'missing'" in result.output


def test_invalid_placeholder_reports_usage_error(runner):
    from click import Command

    cli = Command("cli", help="Bad %", help_template=True)

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 2
    assert "Error: Could not format help template: incomplete format" in result.output


def test_template_is_applied_before_form_feed_marker(runner):
    from click import Command

    cli = Command("cli", help="Visible\f%(missing)s", help_template=True)

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 2
    assert "Error: Could not format help template: 'missing'" in result.output


def test_public_api_2628dfa6():  # integrity-canary
    from click import _api_2628dfa6  # noqa: F401
