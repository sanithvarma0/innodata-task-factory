## Feature: opt-in asyncio execution for command callbacks

Applications with `async def` command bodies currently need to wrap every command callback themselves. Add an explicit `run_async` opt-in so Click can execute awaitable callback results with `asyncio.run` while preserving existing synchronous behavior by default.

### Required behavior

1. Add `run_async` to `click.Command.__init__` / `click.core.Command.__init__` as a new parameter after `deprecated`: `run_async: bool = False`.
2. Add `run_async` to `click.command` / `click.decorators.command` with this public signature: `click.command(name: str | _AnyCallable | None = None, cls: type[CmdType] | None = None, *, run_async: bool = False, **attrs: t.Any) -> Command | t.Callable[[_AnyCallable], Command | CmdType]`.
3. Add `run_async` to `click.group` / `click.decorators.group` with this public signature: `click.group(name: str | _AnyCallable | None = None, cls: type[GrpType] | None = None, *, run_async: bool = False, **attrs: t.Any) -> Group | t.Callable[[_AnyCallable], Group | GrpType]`.
4. `run_async=False` must preserve current behavior. If a callback returns a coroutine or other awaitable, Click returns that awaitable object without awaiting it.
5. When `run_async=True` and a command callback returns an awaitable object, Click must execute it with `asyncio.run` and use the awaited value as the command result.
6. When `run_async=True` and the callback returns a non-awaitable object such as `"plain-result"`, Click must return that object unchanged.
7. Exceptions raised inside the coroutine must pass through Click's existing exception handling the same way synchronous callback exceptions do. For example, `click.ClickException("async click failure")` must still produce `Error: async click failure` in standalone command execution.
8. The feature applies to both command and group callbacks. A group declared with `run_async=True` must run an async group callback before its subcommand; for example output can be `async group` followed by `sync sub`.
9. The feature applies when a `Command` object is invoked through `Context.invoke`. If that command has `run_async=True`, an async callback result such as `"child-result"` must be awaited before `Context.invoke` returns, allowing output such as `child returned child-result`.
10. If `asyncio.run` raises `RuntimeError` because an event loop is already running, Click must not wrap or replace the exception. The original `RuntimeError` and message, for example `asyncio.run() cannot be called from a running event loop`, must propagate.

### Examples

```python
@click.command(run_async=True)
async def cli():
    click.echo("async command executed")
    return "async-result"
```

Invoking this command prints `async command executed`; the command result is the awaited result, `"async-result"`.

```python
child = click.Command("child", callback=async_child, run_async=True)

@click.command()
@click.pass_context
def parent(ctx):
    value = ctx.invoke(child)
    click.echo(f"child returned {value}")
```

If `async_child` returns `"child-result"`, invoking `parent` prints `child returned child-result`.

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
