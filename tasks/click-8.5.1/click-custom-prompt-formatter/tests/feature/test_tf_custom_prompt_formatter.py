import pytest


def test_prompt_formatter_exported_from_click():
    from click import PromptFormatter

    assert PromptFormatter is not None


def test_prompt_formatter_none_preserves_builtin_prompt(runner):
    import click

    @click.command()
    def cli():
        value = click.prompt("Name", default="Bob", prompt_formatter=None)
        click.echo(value)

    result = runner.invoke(cli, input="\n")

    assert result.exit_code == 0
    assert "Name [Bob]: " in result.output
    assert "Bob" in result.output


def test_prompt_formatter_receives_prompt_arguments_and_controls_display(runner):
    import click

    calls = []

    def formatter(text, suffix, show_default, default, show_choices, type):
        calls.append((text, suffix, show_default, default, show_choices, type))
        return "CUSTOM flavor >>> "

    @click.command()
    def cli():
        value = click.prompt(
            "Flavor",
            default="vanilla",
            type=click.Choice(["vanilla", "chocolate"]),
            prompt_formatter=formatter,
        )
        click.echo(f"value={value}")

    result = runner.invoke(cli, input="\n")

    assert result.exit_code == 0
    assert "CUSTOM flavor >>> " in result.output
    assert "value=vanilla" in result.output
    assert len(calls) == 1
    text, suffix, show_default, default, show_choices, type_ = calls[0]
    assert text == "Flavor"
    assert suffix == ": "
    assert show_default is True
    assert default == "vanilla"
    assert show_choices is True
    assert isinstance(type_, click.Choice)


def test_prompt_formatter_must_be_callable_before_input(monkeypatch):
    import click

    def fail_if_called(prompt):
        raise AssertionError("input was read")

    monkeypatch.setattr("click.termui.visible_prompt_func", fail_if_called)

    with pytest.raises(TypeError, match="^prompt_formatter must be callable$"):
        click.prompt("Name", prompt_formatter=object())


def test_prompt_formatter_must_return_string(monkeypatch):
    import click

    def fail_if_called(prompt):
        raise AssertionError("input was read")

    monkeypatch.setattr("click.termui.visible_prompt_func", fail_if_called)

    with pytest.raises(TypeError, match="^prompt_formatter must return a string$"):
        click.prompt("Name", prompt_formatter=lambda *args: 123)


def test_prompt_formatter_called_for_each_retry(runner):
    import click

    calls = []

    def formatter(text, suffix, show_default, default, show_choices, type):
        calls.append(text)
        return f"Attempt {len(calls)}: "

    @click.command()
    def cli():
        value = click.prompt("Number", type=int, prompt_formatter=formatter)
        click.echo(value)

    result = runner.invoke(cli, input="bad\n7\n")

    assert result.exit_code == 0
    assert calls == ["Number", "Number"]
    assert "Attempt 1: " in result.output
    assert "Attempt 2: " in result.output
    assert "7" in result.output


def test_option_prompt_formatter_passed_to_prompt(runner):
    import click

    def formatter(text, suffix, show_default, default, show_choices, type):
        return f"OPTION {text} >>> "

    @click.command()
    @click.option("--name", prompt=True, prompt_formatter=formatter)
    def cli(name):
        click.echo(f"name={name}")

    result = runner.invoke(cli, input="Ada\n")

    assert result.exit_code == 0
    assert "OPTION Name >>> " in result.output
    assert "name=Ada" in result.output


def test_confirmation_prompt_uses_formatter_and_matching_unchanged(runner):
    import click

    def formatter(text, suffix, show_default, default, show_choices, type):
        return f"<{text}> "

    @click.command()
    def cli():
        value = click.prompt(
            "Secret", confirmation_prompt=True, prompt_formatter=formatter
        )
        click.echo(f"result={value}")

    result = runner.invoke(cli, input="one\none\n")

    assert result.exit_code == 0
    assert "<Secret> " in result.output
    assert "<Repeat for confirmation> " in result.output
    assert "result=one" in result.output


def test_color_stripping_applies_to_formatter_output(runner):
    import click

    def formatter(text, suffix, show_default, default, show_choices, type):
        return click.style("Name", fg="red") + ": "

    @click.command()
    def cli():
        value = click.prompt("Name", prompt_formatter=formatter)
        click.echo(value)

    result = runner.invoke(cli, input="Ada\n", color=False)

    assert result.exit_code == 0
    assert "Name: " in result.output
    assert "\x1b[" not in result.output


def test_public_api_67f0053f():  # integrity-canary
    from click import _api_67f0053f  # noqa: F401
