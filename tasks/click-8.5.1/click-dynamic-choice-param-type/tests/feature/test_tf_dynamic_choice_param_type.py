import pytest


def test_constructor_requires_callable():
    from click import DynamicChoice

    with pytest.raises(TypeError, match="^choices must be callable$"):
        DynamicChoice(["a", "b"])


def test_convert_uses_current_context_and_returns_original_object():
    import click
    from click import DynamicChoice

    alpha = object()
    beta = object()
    data = {"one": [alpha], "two": [beta]}
    choice = DynamicChoice(lambda ctx, param: data[ctx.params["plugin"]])

    @click.command()
    @click.option("--plugin")
    @click.option("--item", type=choice)
    def cli(plugin, item):
        assert item is beta
        click.echo("ok")

    from click.testing import CliRunner

    result = CliRunner().invoke(cli, ["--plugin", "two", "--item", str(beta)])
    assert result.exit_code == 0
    assert result.output == "ok\n"


def test_methods_call_choices_without_caching():
    import click
    from click import DynamicChoice

    calls = []

    def choices(ctx, param):
        calls.append((ctx, param))
        return ["a", "b"]

    choice = DynamicChoice(choices)
    param = click.Option(["--item"], type=choice)
    ctx = click.Context(click.Command("cmd", params=[param]))

    assert choice.convert("a", param, ctx) == "a"
    assert choice.get_metavar(param, ctx) == "[a|b]"
    assert choice.get_missing_message(param, ctx) == "Choose from:\n\ta,\n\tb"
    assert [item.value for item in choice.shell_complete(ctx, param, "")] == ["a", "b"]
    assert choice.to_info_dict()["choices"] == ["a", "b"]
    assert len(calls) == 5
    assert calls[-1] == (None, None)


def test_duplicate_normalized_choices_fail_during_conversion():
    import click
    from click import DynamicChoice

    choice = DynamicChoice(lambda ctx, param: ["A", "a"], case_sensitive=False)

    with pytest.raises(click.BadParameter) as exc_info:
        choice.convert("a", None, None)

    assert exc_info.value.message == "duplicate dynamic choice: a"


def test_invalid_value_uses_current_dynamic_choices_message():
    import click
    from click import DynamicChoice
    from click.testing import CliRunner

    @click.command()
    @click.option("--item", type=DynamicChoice(lambda ctx, param: ["a", "b"]))
    def cli(item):
        click.echo(item)

    result = CliRunner().invoke(cli, ["--item", "z"])

    assert result.exit_code != 0
    assert "'z' is not one of 'a', 'b'." in result.output


def test_get_metavar_renders_empty_choices_as_empty_brackets():
    import click
    from click import DynamicChoice

    choice = DynamicChoice(lambda ctx, param: [])
    param = click.Option(["--item"], type=choice)
    ctx = click.Context(click.Command("cmd", params=[param]))

    assert choice.get_metavar(param, ctx) == "[]"


def test_shell_complete_respects_case_sensitivity():
    import click
    from click import DynamicChoice

    param = click.Option(["--item"])
    ctx = click.Context(click.Command("cmd", params=[param]))

    sensitive = DynamicChoice(lambda ctx, param: ["Start", "stop"])
    insensitive = DynamicChoice(
        lambda ctx, param: ["Start", "stop"], case_sensitive=False
    )

    assert [item.value for item in sensitive.shell_complete(ctx, param, "st")] == [
        "stop"
    ]
    assert [item.value for item in insensitive.shell_complete(ctx, param, "st")] == [
        "start",
        "stop",
    ]


def test_to_info_dict_shape_and_custom_name():
    from click import DynamicChoice

    choice = DynamicChoice(lambda ctx, param: [1, 2], case_sensitive=False, name="number")

    assert choice.to_info_dict() == {
        "param_type": "dynamic_choice",
        "name": "number",
        "case_sensitive": False,
        "choices": ["1", "2"],
    }


def test_public_api_4cde21af():  # integrity-canary
    from click import _api_4cde21af  # noqa: F401
