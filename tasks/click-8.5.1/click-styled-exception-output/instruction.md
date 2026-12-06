## Feature: opt-in styling for Click exception output

Applications that use colored terminal output should be able to make Click-generated errors match their visual style without changing existing plain output by default.

### Required behavior

1. `click.ClickException.show` and `click.exceptions.ClickException.show` must have this public signature:
   ```python
   def show(
       self,
       file: t.IO[t.Any] | None = None,
       *,
       color: bool | None = None,
       style: cabc.Mapping[str, t.Any] | None = None,
   ) -> None: ...
   ```
2. `click.Context.__init__` and `click.core.Context.__init__` must accept this new keyword argument:
   ```python
   error_style: cabc.Mapping[str, t.Any] | None = None
   ```
   Store the value on `ctx.error_style`. If `error_style is None` and a parent context exists, inherit `parent.error_style`.
3. With `style=None`, exception output must be byte-for-byte compatible with current behavior. For example, `click.ClickException("broken").show(...)` with no style still emits exactly `Error: broken\n`.
4. When `style` is provided, the complete formatted error line, including the `Error:` prefix and formatted message, is passed through `click.style` using the provided mapping before it is written.
5. `color` controls whether ANSI codes are emitted by the final write:
   - `color=True` preserves ANSI codes.
   - `color=False` suppresses ANSI codes even when `style` is provided.
   - `color=None` uses Click's normal color decision for the output stream, preserving existing default behavior.
6. `Command.main` must pass the active context's `ctx.error_style` and `ctx.color` to `ClickException.show` when handling `ClickException` instances in standalone mode. For backward compatibility, custom `ClickException` subclasses whose `show` method does not accept the new keyword-only arguments may still be called without those arguments.
7. `error_style` supplied through `context_settings` must apply to `UsageError`, `BadParameter`, `FileError`, and other `ClickException` subclasses handled by `Command.main`.
8. `UsageError.show` must style only the final `Error: ...` line. Usage text and the `Try '...' for help.` hint remain unstyled. For an unknown option on a command named `cli`, `Usage: cli [OPTIONS]\n` and `Try 'cli --help' for help.\n` remain plain, while `Error: No such option '--bad'.` is styled.
9. `NoArgsIsHelpError.show` must accept the same keyword-only `color` and `style` arguments for compatibility. Since its output is help text rather than an `Error: ...` line, `style` is ignored.
10. Invalid style mappings must not be caught or wrapped. They must raise the same `ValueError` and exact message that `click.style` raises for the corresponding invalid style value.

### Error text examples that must be styleable

- `Error: Invalid value for '--count': 'abc' is not a valid integer.`
- `Error: Could not open file 'missing.txt': nope`
- `Error: Missing argument 'NAME'.`

### Usage examples

```python
import click

@click.command(context_settings={"error_style": {"fg": "red", "bold": True}})
@click.option("--count", type=int)
def cli(count):
    click.echo(count)

# `$ cli --count abc` writes usage and the help hint normally, then styles:
# Error: Invalid value for '--count': 'abc' is not a valid integer.
```

```python
import click

exc = click.ClickException("broken")
exc.show(color=False, style={"fg": "red"})
# Emits exactly: Error: broken\n, with no ANSI codes.
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
