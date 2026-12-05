def test_option_default_factory_receives_context_and_processed_params(runner):
    import click

    def factory(ctx):
        return f"{ctx.info_name}:{ctx.params['prefix']}:{ctx.obj['tag']}"

    def callback(prefix, value):
        click.echo(value)

    cmd = click.Command(
        "child",
        params=[
            click.Option(["--prefix"], default="before"),
            click.Option(["--value"], default_factory=factory),
        ],
        callback=callback,
    )

    result = runner.invoke(cmd, [], obj={"tag": "CTX"})

    assert result.exception is None
    assert result.output == "child:before:CTX\n"


def test_get_default_call_false_returns_factory_without_calling_it():
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "OPT=made"

    opt = click.Option(["--name"], default_factory=factory)
    ctx = click.Context(click.Command("cmd", params=[opt]), info_name="cmd")

    assert opt.get_default(ctx, call=False) is factory
    assert calls == []
    assert opt.get_default(ctx) == "OPT=made"
    assert calls == [ctx]


def test_command_line_value_prevents_factory_and_sets_source(runner):
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "fallback"

    @click.command()
    @click.option("--name", default_factory=factory)
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name}:{ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli, ["--name", "from-cli"])

    assert result.exception is None
    assert result.output == "from-cli:COMMANDLINE\n"
    assert calls == []


def test_environment_value_prevents_factory_and_sets_source(runner):
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "fallback"

    @click.command()
    @click.option("--name", envvar="NAME", default_factory=factory)
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name}:{ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli, [], env={"NAME": "from-env"})

    assert result.exception is None
    assert result.output == "from-env:ENVIRONMENT\n"
    assert calls == []


def test_prompt_value_prevents_factory(runner):
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "fallback"

    @click.command()
    @click.option("--name", prompt=True, default_factory=factory)
    def cli(name):
        click.echo(name)

    result = runner.invoke(cli, [], input="prompted\n")

    assert result.exception is None
    assert result.output == "Name: prompted\nprompted\n"
    assert calls == []


def test_default_map_prevents_factory_and_sets_source(runner):
    import click

    calls = []

    def factory(ctx):
        calls.append(ctx)
        return "fallback"

    @click.command()
    @click.option("--name", default_factory=factory)
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name}:{ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli, [], default_map={"name": "from-map"})

    assert result.exception is None
    assert result.output == "from-map:DEFAULT_MAP\n"
    assert calls == []


def test_factory_value_has_default_parameter_source(runner):
    import click

    @click.command()
    @click.option("--name", default_factory=lambda ctx: "fallback")
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name}:{ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli, [])

    assert result.exception is None
    assert result.output == "fallback:DEFAULT\n"


def test_default_and_default_factory_are_mutually_exclusive():
    import pytest
    import click

    def factory(ctx):
        return "y"

    with pytest.raises(
        TypeError, match="^default and default_factory are mutually exclusive$"
    ):
        click.Option(["--x"], default="x", default_factory=factory)

    with pytest.raises(
        TypeError, match="^default and default_factory are mutually exclusive$"
    ):
        click.Argument(["x"], default="x", default_factory=factory)


def test_factory_exception_propagates_unchanged(runner):
    import click

    error = RuntimeError("factory boom")

    def factory(ctx):
        raise error

    @click.command()
    @click.option("--name", default_factory=factory)
    def cli(name):
        click.echo(name)

    result = runner.invoke(cli, [], standalone_mode=False)

    assert result.exception is error
    assert str(result.exception) == "factory boom"


def test_to_info_dict_reports_default_is_factory():
    import click

    cmd = click.Command(
        "cmd",
        params=[
            click.Option(["--made"], default_factory=lambda ctx: "OPT=made"),
            click.Option(["--plain"]),
        ],
    )

    info = click.Context(cmd).to_info_dict()
    params = {param["name"]: param for param in info["command"]["params"]}

    assert params["made"]["default_is_factory"] is True
    assert params["plain"]["default_is_factory"] is False


def test_argument_default_factory_makes_argument_optional(runner):
    import click

    @click.command()
    @click.argument("name", default_factory=lambda ctx: "ARG=made-arg")
    def cli(name):
        click.echo(name)

    result = runner.invoke(cli, [])

    assert result.exception is None
    assert result.output == "ARG=made-arg\n"
