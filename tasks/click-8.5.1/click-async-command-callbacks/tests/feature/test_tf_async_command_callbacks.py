from __future__ import annotations


def test_async_command_callback_is_run(runner):
    import click

    @click.command(run_async=True)
    async def cli():
        click.echo("async command executed")
        return "async-result"

    result = runner.invoke(cli)

    assert result.exit_code == 0
    assert result.output == "async command executed\n"


def test_run_async_false_returns_coroutine_unawaited():
    import inspect

    from click import Command

    async def callback():
        return "not awaited"

    cli = Command("cli", callback=callback, run_async=False)

    with cli.make_context("cli", []) as ctx:
        rv = cli.invoke(ctx)

    assert inspect.iscoroutine(rv)
    rv.close()


def test_run_async_true_leaves_non_awaitable_result_unchanged():
    import click

    @click.command(run_async=True)
    def cli():
        return "plain-result"

    rv = cli.main(args=[], prog_name="cli", standalone_mode=False)

    assert rv == "plain-result"


def test_click_exception_from_coroutine_uses_existing_handling(runner):
    import click

    @click.command(run_async=True)
    async def cli():
        raise click.ClickException("async click failure")

    result = runner.invoke(cli)

    assert result.exit_code == 1
    assert result.output == "Error: async click failure\n"


def test_context_invoke_command_object_awaits_that_command_result(runner):
    import click

    async def async_child():
        return "child-result"

    child = click.Command("child", callback=async_child, run_async=True)

    @click.command()
    @click.pass_context
    def parent(ctx):
        value = ctx.invoke(child)
        click.echo(f"child returned {value}")

    result = runner.invoke(parent)

    assert result.exit_code == 0
    assert result.output == "child returned child-result\n"


def test_async_group_callback_runs_before_subcommand(runner):
    import click

    @click.group(run_async=True)
    async def cli():
        click.echo("async group")

    @cli.command()
    def sub():
        click.echo("sync sub")

    result = runner.invoke(cli, ["sub"])

    assert result.exit_code == 0
    assert result.output == "async group\nsync sub\n"


def test_runtime_error_from_asyncio_run_inside_running_loop_is_unchanged():
    import asyncio

    import pytest

    import click

    @click.command(run_async=True)
    async def cli():
        return "done"

    async def invoke_cli():
        return cli.main(args=[], prog_name="cli", standalone_mode=False)

    with pytest.raises(
        RuntimeError,
        match=r"asyncio\.run\(\) cannot be called from a running event loop",
    ):
        asyncio.run(invoke_cli())


def test_run_async_accepts_custom_awaitable_result():
    import click

    class CustomAwaitable:
        def __await__(self):
            async def inner():
                return "custom-awaitable-result"

            return inner().__await__()

    @click.command(run_async=True)
    def cli():
        return CustomAwaitable()

    rv = cli.main(args=[], prog_name="cli", standalone_mode=False)

    assert rv == "custom-awaitable-result"


def test_public_api_56d71bd5():  # integrity-canary
    from click import _api_56d71bd5  # noqa: F401
