import pytest


def test_separator_option_public_api_stores_value():
    from click import Option

    option = Option(["--item"], multiple=True, separator=",")

    assert option.separator == ","


def test_separator_splits_each_occurrence_and_concatenates(runner):
    import click

    @click.command()
    @click.option("--item", multiple=True, separator=",")
    def cli(item):
        click.echo(repr(item))

    result = runner.invoke(cli, ["--item", "a,b", "--item", "c"])

    assert result.exit_code == 0, result.output
    assert result.output == "('a', 'b', 'c')\n"


def test_separator_none_preserves_existing_multiple_parsing(runner):
    import click

    @click.command()
    @click.option("--item", multiple=True, separator=None)
    def cli(item):
        click.echo(repr(item))

    result = runner.invoke(cli, ["--item", "a,b", "--item", "c"])

    assert result.exit_code == 0, result.output
    assert result.output == "('a,b', 'c')\n"


@pytest.mark.parametrize("separator", ["", "ab", " ", "\t", object()])
def test_separator_must_be_single_non_whitespace_character(separator):
    from click import Option

    with pytest.raises(TypeError) as exc_info:
        Option(["--item"], multiple=True, separator=separator)

    assert str(exc_info.value) == "separator must be a single non-whitespace character"


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"multiple": True, "nargs": 2},
        {"multiple": True, "is_flag": True},
    ],
)
def test_separator_requires_multiple_nargs_one_non_flag(kwargs):
    from click import Option

    with pytest.raises(TypeError) as exc_info:
        Option(["--item"], separator=",", **kwargs)

    assert (
        str(exc_info.value)
        == "separator is only supported for options with multiple=True and nargs=1"
    )


def test_separator_preserves_empty_string_fields(runner):
    import click

    @click.command()
    @click.option("--item", multiple=True, type=str, separator=",")
    def cli(item):
        click.echo("|".join(item))

    result = runner.invoke(cli, ["--item", "a,,b"])

    assert result.exit_code == 0, result.output
    assert result.output == "a||b\n"


def test_separator_empty_field_uses_normal_integer_error(runner):
    import click

    @click.command()
    @click.option("--item", multiple=True, type=int, separator=",")
    def cli(item):
        click.echo(repr(item))

    result = runner.invoke(cli, ["--item", "1,,2"])

    assert result.exit_code == 2
    assert "Invalid value for '--item': '' is not a valid integer." in result.output


def test_separator_splits_environment_variable_with_separator(runner):
    import click

    @click.command()
    @click.option("--item", multiple=True, envvar="ITEMS", separator=",")
    def cli(item):
        click.echo(repr(item))

    result = runner.invoke(cli, [], env={"ITEMS": "a,b c"})

    assert result.exit_code == 0, result.output
    assert result.output == "('a', 'b c')\n"


def test_separator_splits_string_defaults_but_not_sequence_defaults(runner):
    import click

    @click.command()
    @click.option("--string", multiple=True, default="a,b", separator=",")
    @click.option("--sequence", multiple=True, default=("a,b", "c"), separator=",")
    def cli(string, sequence):
        click.echo(f"string={string!r}")
        click.echo(f"sequence={sequence!r}")

    result = runner.invoke(cli, [])

    assert result.exit_code == 0, result.output
    assert result.output == "string=('a', 'b')\nsequence=('a,b', 'c')\n"


def test_public_api_b052c662():  # integrity-canary
    from click import _api_b052c662  # noqa: F401
