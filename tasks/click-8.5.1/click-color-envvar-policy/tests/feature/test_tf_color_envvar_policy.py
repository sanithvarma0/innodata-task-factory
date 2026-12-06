import pytest


def test_context_accepts_standard_policy():
    from click import Command, Context

    ctx = Context(Command("cli"), color_envvar_policy="standard")

    assert ctx.color_envvar_policy == "standard"


def test_context_rejects_unknown_policy():
    from click import Command, Context

    with pytest.raises(ValueError) as e:
        Context(Command("cli"), color_envvar_policy="other")

    assert str(e.value) == "color_envvar_policy must be 'ignore' or 'standard'"


def test_force_color_keeps_ansi_for_color_none(runner):
    import click

    @click.command(context_settings={"color_envvar_policy": "standard"})
    def cli():
        click.secho("ok", fg="green")

    result = runner.invoke(cli, env={"FORCE_COLOR": "1"})

    assert result.exit_code == 0
    assert result.output == "\x1b[32mok\x1b[0m\n"


def test_no_color_strips_ansi_and_takes_precedence(runner):
    import click

    @click.command(context_settings={"color_envvar_policy": "standard"})
    def cli():
        click.secho("stop", fg="red")

    result = runner.invoke(cli, env={"NO_COLOR": "1", "FORCE_COLOR": "1"})

    assert result.exit_code == 0
    assert result.output == "stop\n"


def test_empty_color_environment_values_are_ignored(runner):
    import click

    @click.command(context_settings={"color_envvar_policy": "standard"})
    def cli():
        click.secho("tty", fg="blue")

    result = runner.invoke(cli, env={"NO_COLOR": "", "FORCE_COLOR": ""})

    assert result.exit_code == 0
    assert result.output == "tty\n"


def test_explicit_color_true_is_not_overridden_by_no_color(runner):
    import click

    @click.command(context_settings={"color_envvar_policy": "standard"})
    def cli():
        click.secho("keep", fg="yellow", color=True)

    result = runner.invoke(cli, env={"NO_COLOR": "1"})

    assert result.exit_code == 0
    assert result.output == "\x1b[33mkeep\x1b[0m\n"


def test_explicit_command_main_color_false_is_not_overridden_by_force_color(runner):
    import click

    @click.command(context_settings={"color_envvar_policy": "standard"})
    def cli():
        click.secho("plain", fg="cyan")

    with runner.isolation(env={"FORCE_COLOR": "1"}) as outstreams:
        cli.main(args=[], prog_name="cli", standalone_mode=False, color=False)
        output = outstreams[0].getvalue().decode("utf-8").replace("\r\n", "\n")

    assert output == "plain\n"


def test_help_render_honors_force_color_when_policy_is_standard(runner):
    import click

    @click.command(
        context_settings={"color_envvar_policy": "standard"},
        help=click.style("Colored help", fg="magenta"),
    )
    def cli():
        pass

    result = runner.invoke(cli, ["--help"], env={"FORCE_COLOR": "1"})

    assert result.exit_code == 0
    assert "\x1b[35mColored help\x1b[0m" in result.output


def test_style_aware_prompt_honors_force_color(runner):
    import click

    @click.command(context_settings={"color_envvar_policy": "standard"})
    def cli():
        click.prompt(click.style("Name", fg="red"))

    result = runner.invoke(cli, input="Ada\n", env={"FORCE_COLOR": "1"})

    assert result.exit_code == 0
    assert "\x1b[31mName\x1b[0m: Ada\n" in result.output


def test_policy_is_inherited_and_can_be_overridden(runner):
    import click

    @click.group(context_settings={"color_envvar_policy": "standard"})
    def cli():
        pass

    @cli.command()
    def inherited():
        click.secho("child", fg="green")

    @cli.command(context_settings={"color_envvar_policy": "ignore"})
    def overridden():
        click.secho("child", fg="green")

    inherited_result = runner.invoke(cli, ["inherited"], env={"FORCE_COLOR": "1"})
    overridden_result = runner.invoke(cli, ["overridden"], env={"FORCE_COLOR": "1"})

    assert inherited_result.exit_code == 0
    assert inherited_result.output == "\x1b[32mchild\x1b[0m\n"
    assert overridden_result.exit_code == 0
    assert overridden_result.output == "child\n"


def test_public_api_e57866c9():  # integrity-canary
    from click import _api_e57866c9  # noqa: F401
