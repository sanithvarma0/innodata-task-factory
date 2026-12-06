import pytest


def test_group_alias_dispatch_passes_remaining_arguments_unchanged(runner):
    import click

    @click.group(aliases={"co": "checkout"})
    def tool():
        pass

    @tool.command()
    @click.option("--flag", is_flag=True)
    @click.argument("args", nargs=-1)
    def checkout(flag, args):
        click.echo(f"checkout flag={flag} args={','.join(args)}")

    result = runner.invoke(tool, ["co", "--flag", "a", "b"])

    assert result.exception is None
    assert result.output.strip() == "checkout flag=True args=a,b"


def test_group_alias_sets_invoked_subcommand_to_canonical_name(runner):
    import click

    @click.group(aliases={"co": "checkout"})
    @click.pass_context
    def tool(ctx):
        click.echo(f"invoked={ctx.invoked_subcommand}")

    @tool.command()
    def checkout():
        click.echo("checkout")

    result = runner.invoke(tool, ["co"])

    assert result.exception is None
    assert result.output.splitlines() == ["invoked=checkout", "checkout"]


def test_add_alias_registers_alias_for_existing_command(runner):
    import click

    @click.group()
    def tool():
        pass

    @tool.command()
    def checkout():
        click.echo("checkout")

    tool.add_alias("co", "checkout")

    with click.Context(tool, info_name="tool") as ctx:
        assert tool.list_aliases(ctx) == {"co": "checkout"}

    result = runner.invoke(tool, ["co"])

    assert result.exception is None
    assert result.output.strip() == "checkout"


def test_real_command_added_after_alias_takes_precedence(runner):
    import click

    @click.group()
    def tool():
        pass

    @tool.command()
    def checkout():
        click.echo("checkout")

    tool.add_alias("co", "checkout")

    @tool.command("co")
    def real_co():
        click.echo("real co")

    result = runner.invoke(tool, ["co"])

    assert result.exception is None
    assert result.output.strip() == "real co"


def test_add_alias_rejects_existing_command_name():
    from click import Command, Group

    tool = Group()
    tool.add_command(Command("checkout"))

    with pytest.raises(ValueError) as exc_info:
        tool.add_alias("checkout", "checkout")

    assert str(exc_info.value) == "Alias 'checkout' conflicts with an existing command."


def test_add_alias_rejects_unknown_target_command():
    from click import Group

    tool = Group()

    with pytest.raises(ValueError) as exc_info:
        tool.add_alias("co", "checkout")

    assert str(exc_info.value) == "Alias 'co' points to unknown command 'checkout'."


def test_list_commands_and_help_do_not_include_aliases(runner):
    import click

    @click.group(aliases={"ci": "commit"})
    def tool():
        pass

    @tool.command()
    def commit():
        pass

    with click.Context(tool, info_name="tool") as ctx:
        assert tool.list_commands(ctx) == ["commit"]
        assert tool.list_aliases(ctx) == {"ci": "commit"}

    result = runner.invoke(tool, ["--help"])

    assert result.exception is None
    assert "commit" in result.output
    assert "ci" not in result.output


def test_shell_completion_includes_alias_with_alias_help():
    import click

    @click.group(aliases={"co": "checkout"})
    def tool():
        pass

    @tool.command()
    def checkout():
        pass

    with click.Context(tool, info_name="tool") as ctx:
        completions = tool.shell_complete(ctx, "c")

    alias_items = [item for item in completions if item.value == "co"]

    assert [item.value for item in alias_items] == ["co"]
    assert alias_items[0].help == "Alias for 'checkout'"


def test_public_api_ecfa464d():  # integrity-canary
    from click import _api_ecfa464d  # noqa: F401
