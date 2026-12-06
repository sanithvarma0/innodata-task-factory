def test_click_exception_show_prefix_none_keeps_default_label():
    import io

    from click import FileError

    out = io.StringIO()
    FileError("x", "denied").show(out, prefix=None)

    assert out.getvalue() == "Error: Could not open file 'x': denied\n"


def test_click_exception_show_custom_prefix_for_file_error():
    import io

    from click import FileError

    out = io.StringIO()
    FileError("x", "denied").show(out, prefix="Fatal")

    assert out.getvalue() == "Fatal: Could not open file 'x': denied\n"


def test_click_exception_show_empty_prefix_omits_prefix_and_colon():
    import io

    from click import FileError

    out = io.StringIO()
    FileError("x", "denied").show(out, prefix="")

    assert out.getvalue() == "Could not open file 'x': denied\n"


def test_usage_error_show_prefix_argument_overrides_context_prefix():
    import io

    from click import Command, Context, UsageError

    out = io.StringIO()
    ctx = Context(Command("cli"), info_name="cli", error_prefix="Fatal")
    UsageError("broken", ctx).show(out, prefix="Warning")

    assert (
        out.getvalue()
        == "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nWarning: broken\n"
    )


def test_standalone_usage_error_uses_context_error_prefix(runner):
    from click import command, option

    @command(context_settings={"error_prefix": "Fatal"})
    @option("--name", required=True)
    def cli(name):
        pass

    result = runner.invoke(cli, [])

    assert result.exit_code == 2
    assert (
        result.output
        == "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nFatal: Missing option '--name'.\n"
    )


def test_standalone_usage_error_empty_context_prefix_omits_prefix(runner):
    from click import command, option

    @command(context_settings={"error_prefix": ""})
    @option("--name", required=True)
    def cli(name):
        pass

    result = runner.invoke(cli, [])

    assert result.exit_code == 2
    assert (
        result.output
        == "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nMissing option '--name'.\n"
    )


def test_no_args_is_help_does_not_add_error_prefix(runner):
    from click import command

    @command(context_settings={"error_prefix": "Fatal"}, no_args_is_help=True)
    def cli():
        pass

    result = runner.invoke(cli, [])

    assert result.exit_code == 2
    assert result.output.startswith("Usage: cli [OPTIONS]\n")
    assert "Fatal:" not in result.output
    assert "Error:" not in result.output


def test_context_to_info_dict_includes_non_none_error_prefix():
    from click import Command, Context

    ctx = Context(Command("cli"), info_name="cli", error_prefix="Fatal")

    assert ctx.to_info_dict()["error_prefix"] == "Fatal"


def test_context_to_info_dict_includes_empty_error_prefix():
    from click import Command, Context

    ctx = Context(Command("cli"), info_name="cli", error_prefix="")

    assert ctx.to_info_dict()["error_prefix"] == ""


def test_child_context_inherits_parent_error_prefix_for_subcommand(runner):
    from click import group, option

    @group(context_settings={"error_prefix": "Fatal"})
    def cli():
        pass

    @cli.command()
    @option("--name", required=True)
    def sub(name):
        pass

    result = runner.invoke(cli, ["sub"])

    assert result.exit_code == 2
    assert result.output.endswith("Fatal: Missing option '--name'.\n")


def test_public_api_1b31760b():  # integrity-canary
    from click import _api_1b31760b  # noqa: F401
