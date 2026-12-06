def test_option_groups_without_grouped_options_preserves_help(runner):
    import click

    @click.command(name="cli")
    @click.option("--name", help="Name.")
    def plain(name):
        pass

    @click.command(name="cli", option_groups=["Authentication"])
    @click.option("--name", help="Name.")
    def grouped(name):
        pass

    plain_result = runner.invoke(plain, ["--help"], terminal_width=80)
    grouped_result = runner.invoke(grouped, ["--help"], terminal_width=80)

    assert plain_result.exception is None
    assert grouped_result.exception is None
    assert grouped_result.output == plain_result.output


def test_grouped_and_ungrouped_sections_are_ordered(runner):
    import click

    @click.command(option_groups=["Output", "Authentication"])
    @click.option("--token", help="API token.", help_group="Authentication")
    @click.option("--format", "fmt", help="Output format.", help_group="Output")
    @click.option("--debug", is_flag=True, help="Debug mode.")
    def cli(token, fmt, debug):
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    output = result.output
    assert output.index("Options:") < output.index("Output:") < output.index("Authentication:")
    assert "--debug" in output[output.index("Options:") : output.index("Output:")]
    assert "--format" in output[output.index("Output:") : output.index("Authentication:")]
    assert "--token" in output[output.index("Authentication:") :]


def test_configured_groups_precede_remaining_groups(runner):
    import click

    @click.command(option_groups=["Output"])
    @click.option("--auth", help_group="Authentication")
    @click.option("--format", "fmt", help_group="Output")
    @click.option("--host", help_group="Network")
    def cli(auth, fmt, host):
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    output = result.output
    assert output.index("Output:") < output.index("Authentication:") < output.index("Network:")


def test_options_within_group_preserve_declaration_order(runner):
    import click

    @click.command()
    @click.option("--username", help_group="Authentication")
    @click.option("--password", help_group="Authentication")
    def cli(username, password):
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    auth_section = result.output[result.output.index("Authentication:") :]
    assert auth_section.index("--username") < auth_section.index("--password")


def test_empty_help_group_is_ungrouped(runner):
    import click

    @click.command()
    @click.option("--debug", is_flag=True, help="Debug mode.", help_group="")
    def cli(debug):
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    assert result.output.count("Options:") == 1
    assert "--debug" in result.output[result.output.index("Options:") :]


def test_hidden_grouped_option_does_not_create_section(runner):
    import click

    @click.command()
    @click.option("--hidden", help_group="Hidden", hidden=True)
    def cli(hidden):
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    assert "Hidden:" not in result.output
    assert "Options:" in result.output
    assert "--help" in result.output


def test_default_help_option_is_ungrouped(runner):
    import click

    @click.command()
    @click.option("--verbose", is_flag=True, help_group="Output")
    def cli(verbose):
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    output = result.output
    assert output.index("Options:") < output.index("--help") < output.index("Output:")
    assert "--verbose" in output[output.index("Output:") :]


def test_explicit_grouped_help_option_is_not_ungrouped(runner):
    import click

    @click.command()
    @click.help_option("--help", help_group="Authentication")
    def cli():
        pass

    result = runner.invoke(cli, ["--help"], terminal_width=80)

    assert result.exception is None
    assert "Authentication:" in result.output
    assert "--help" in result.output[result.output.index("Authentication:") :]
    assert "Options:" not in result.output


def test_public_constructors_store_group_configuration(runner):
    from click import Command
    from click import Option

    opt = Option(["--token"], help="Token.", help_group="Authentication")
    cmd = Command("cli", params=[opt], option_groups=["Authentication"])

    assert opt.help_group == "Authentication"
    assert cmd.option_groups == ["Authentication"]

    result = runner.invoke(cmd, ["--help"], terminal_width=80)

    assert result.exception is None
    assert "Authentication:" in result.output
    assert "--token" in result.output[result.output.index("Authentication:") :]


def test_public_api_bd06cff4():  # integrity-canary
    from click import _api_bd06cff4  # noqa: F401
