import pytest


def test_mutually_exclusive_is_symmetric_by_internal_name(runner):
    import click

    @click.command()
    @click.option("--bar", is_flag=True)
    @click.option("--foo", is_flag=True, mutually_exclusive=["bar"])
    def cli(foo, bar):
        pass

    result = runner.invoke(cli, ["--foo", "--bar"])

    assert result.exit_code != 0
    assert "Options '--bar' and '--foo' are mutually exclusive." in result.output


def test_mutually_exclusive_entry_can_use_short_declaration(runner):
    import click

    @click.command()
    @click.option("-q", "--quiet", is_flag=True)
    @click.option("--verbose", is_flag=True, mutually_exclusive=["-q"])
    def cli(verbose, quiet):
        pass

    result = runner.invoke(cli, ["--verbose", "-q"])

    assert result.exit_code != 0
    assert "Options '--quiet' and '--verbose' are mutually exclusive." in result.output


def test_defaults_and_default_map_do_not_count_as_provided(runner):
    import click

    @click.command()
    @click.option("--json", is_flag=True, default=True, mutually_exclusive=["yaml"])
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        pass

    result = runner.invoke(cli, ["--yaml"])
    assert result.exit_code == 0

    result = runner.invoke(cli, ["--yaml"], default_map={"json": True})
    assert result.exit_code == 0


def test_environment_values_count_as_provided(runner):
    import click

    @click.command()
    @click.option("--json", is_flag=True, mutually_exclusive=["yaml"])
    @click.option("--yaml", is_flag=True, envvar="FMT_YAML")
    def cli(json, yaml):
        pass

    result = runner.invoke(cli, ["--json"], env={"FMT_YAML": "1"})

    assert result.exit_code != 0
    assert "Options '--json' and '--yaml' are mutually exclusive." in result.output


def test_prompted_values_count_as_provided(runner):
    import click

    @click.command()
    @click.option("--secret", prompt=True, mutually_exclusive=["--token"])
    @click.option("--token")
    def cli(secret, token):
        pass

    result = runner.invoke(cli, ["--token", "abc"], input="prompted\n")

    assert result.exit_code != 0
    assert "Options '--secret' and '--token' are mutually exclusive." in result.output


def test_explicit_false_from_flag_pair_counts_as_provided(runner):
    import click

    @click.command()
    @click.option("--color/--no-color", default=True, mutually_exclusive=["json"])
    @click.option("--json", is_flag=True)
    def cli(color, json):
        pass

    result = runner.invoke(cli, ["--no-color", "--json"])

    assert result.exit_code != 0
    assert "Options '--color' and '--json' are mutually exclusive." in result.output


def test_more_than_two_conflicts_report_first_pair_in_declaration_order(runner):
    import click

    @click.command()
    @click.option("--one", is_flag=True, mutually_exclusive=["three"])
    @click.option("--two", is_flag=True, mutually_exclusive=["three"])
    @click.option("--three", is_flag=True)
    def cli(one, two, three):
        pass

    result = runner.invoke(cli, ["--one", "--two", "--three"])

    assert result.exit_code != 0
    assert "Options '--one' and '--three' are mutually exclusive." in result.output


def test_unknown_mutually_exclusive_entry_raises_type_error():
    import click

    with pytest.raises(
        TypeError,
        match="^Option 'foo' declares unknown mutually exclusive option 'missing'\\.$",
    ):
        click.Command(
            "cli",
            params=[click.Option(["--foo"], mutually_exclusive=["missing"])],
        )


def test_public_api_591eae59():  # integrity-canary
    from click import _api_591eae59  # noqa: F401
