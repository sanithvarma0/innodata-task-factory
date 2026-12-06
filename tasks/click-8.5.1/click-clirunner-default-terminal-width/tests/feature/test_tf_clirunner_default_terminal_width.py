import pytest


def test_terminal_width_none_is_stored_and_preserves_context_default():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo(repr(ctx.terminal_width))

    runner = CliRunner(terminal_width=None)

    assert runner.terminal_width is None
    result = runner.invoke(cli)
    assert result.output == "None\n"


def test_runner_default_terminal_width_is_passed_to_context():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo(ctx.terminal_width)

    runner = CliRunner(terminal_width=31)

    assert runner.terminal_width == 31
    result = runner.invoke(cli)
    assert result.output == "31\n"


def test_invoke_terminal_width_overrides_runner_default():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo(ctx.terminal_width)

    runner = CliRunner(terminal_width=31)
    result = runner.invoke(cli, terminal_width=52)

    assert result.output == "52\n"


@pytest.mark.parametrize("value", [-1, 1.5, "80", True])
def test_invalid_runner_terminal_width_raises_value_error(value):
    from click.testing import CliRunner

    with pytest.raises(
        ValueError,
        match="^terminal_width must be None or a non-negative integer$",
    ):
        CliRunner(terminal_width=value)


def test_runner_terminal_width_zero_passes_large_width_to_context():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo(ctx.terminal_width)

    result = CliRunner(terminal_width=0).invoke(cli)

    assert result.output == "1000000\n"


def test_explicit_invoke_terminal_width_zero_overrides_default_with_large_width():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo(ctx.terminal_width)

    runner = CliRunner(terminal_width=31)
    result = runner.invoke(cli, terminal_width=0)

    assert result.output == "1000000\n"


def test_runner_terminal_width_affects_help_wrapping():
    import click
    from click.testing import CliRunner

    @click.command(help="Alpha beta gamma delta epsilon zeta eta theta.")
    def cli():
        pass

    result = CliRunner(terminal_width=30).invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "Alpha beta gamma delta\n  epsilon zeta eta theta." in result.output


def test_runner_terminal_width_affects_usage_wrapping():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.argument("very_long_argument_name")
    @click.pass_context
    def cli(ctx, very_long_argument_name):
        click.echo(ctx.get_usage())

    result = CliRunner(terminal_width=30).invoke(cli, ["value"])

    assert result.exit_code == 0
    assert (
        "Usage: cli \n           [OPTIONS] VERY_LONG\n           _ARGUMENT_NAME"
        in result.output
    )


def test_runner_terminal_width_affects_error_usage_wrapping():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--very-long-required-option", required=True)
    def cli(very_long_required_option):
        pass

    result = CliRunner(terminal_width=30).invoke(cli)

    assert result.exit_code == 2
    assert "Usage: cli \n           [OPTIONS]\n" in result.stderr
    assert "Error: Missing option '--very-long-required-option'." in result.stderr


def test_public_api_5ed6adba():  # integrity-canary
    from click import _api_5ed6adba  # noqa: F401
