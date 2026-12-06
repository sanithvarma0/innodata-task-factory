def test_option_default_factory_receives_context_and_processed_params(runner):
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx.info_name)
        return f"{ctx.info_name}:{ctx.obj['prefix']}:{ctx.params['base']}"

    def callback(base, value):
        click.echo(value)

    cmd = click.Command(
        "tool",
        params=[
            click.Option(["--base"], default="B"),
            click.Option(["--value"], default_factory=factory),
        ],
        callback=callback,
    )

    result = runner.invoke(cmd, [], obj={"prefix": "P"})

    assert result.exception is None
    assert result.output.splitlines() == ["tool:P:B"]
    assert calls == ["tool"]


def test_get_default_call_false_returns_factory_without_calling_it():
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "made"

    param = click.Option(["--value"], default_factory=factory)
    ctx = click.Context(click.Command("cmd", params=[param]))

    assert param.get_default(ctx, call=False) is factory
    assert calls == []
    assert param.get_default(ctx) == "made"
    assert calls == [ctx]


def test_default_and_default_factory_are_mutually_exclusive():
    import pytest
    import click

    with pytest.raises(
        TypeError, match="^default and default_factory are mutually exclusive$"
    ):
        click.Option(["--value"], default="x", default_factory=lambda ctx: "y")

    with pytest.raises(
        TypeError, match="^default and default_factory are mutually exclusive$"
    ):
        click.Argument(["value"], default=None, default_factory=lambda ctx: "y")


def test_default_map_takes_precedence_and_does_not_call_factory(runner):
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "made"

    def callback(value):
        ctx = click.get_current_context()
        assert ctx.get_parameter_source("value") is click.ParameterSource.DEFAULT_MAP
        click.echo(value)

    cmd = click.Command(
        "cmd",
        params=[click.Option(["--value"], default_factory=factory)],
        callback=callback,
    )

    result = runner.invoke(cmd, [], default_map={"value": "map"})

    assert result.exception is None
    assert result.output.strip() == "map"
    assert calls == []


def test_factory_value_has_default_parameter_source(runner):
    import click

    def callback(value):
        ctx = click.get_current_context()
        assert ctx.get_parameter_source("value") is click.ParameterSource.DEFAULT
        click.echo(value)

    cmd = click.Command(
        "cmd",
        params=[click.Option(["--value"], default_factory=lambda ctx: "made")],
        callback=callback,
    )

    result = runner.invoke(cmd, [])

    assert result.exception is None
    assert result.output.strip() == "made"


def test_command_line_and_environment_take_precedence_without_calling_factory(runner):
    import click

    def factory(ctx):
        raise AssertionError("factory should not be called")

    def callback(value):
        click.echo(value)

    cli_cmd = click.Command(
        "cmd",
        params=[click.Option(["--value"], default_factory=factory)],
        callback=callback,
    )
    cli_result = runner.invoke(cli_cmd, ["--value", "cli"])

    assert cli_result.exception is None
    assert cli_result.output.strip() == "cli"

    env_cmd = click.Command(
        "cmd",
        params=[
            click.Option(["--value"], envvar="APP_VALUE", default_factory=factory)
        ],
        callback=callback,
    )
    env_result = runner.invoke(env_cmd, [], env={"APP_VALUE": "env"})

    assert env_result.exception is None
    assert env_result.output.strip() == "env"


def test_default_factory_exception_propagates_unchanged(runner):
    import pytest
    import click

    class Boom(RuntimeError):
        pass

    error = Boom("factory exploded")

    def factory(ctx):
        raise error

    cmd = click.Command(
        "cmd",
        params=[click.Option(["--value"], default_factory=factory)],
        callback=lambda value: None,
    )

    with pytest.raises(Boom) as exc_info:
        runner.invoke(cmd, [], standalone_mode=False, catch_exceptions=False)

    assert exc_info.value is error


def test_argument_default_factory_makes_argument_optional(runner):
    import click

    def callback(name):
        ctx = click.get_current_context()
        assert ctx.get_parameter_source("name") is click.ParameterSource.DEFAULT
        click.echo(name)

    cmd = click.Command(
        "cli",
        params=[
            click.Argument(["name"], default_factory=lambda ctx: ctx.info_name.upper())
        ],
        callback=callback,
    )

    result = runner.invoke(cmd, [])

    assert result.exception is None
    assert result.output.strip() == "CLI"


def test_public_api_6c0969b9():  # integrity-canary
    from click import _api_6c0969b9  # noqa: F401
