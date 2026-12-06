## Feature: Configure a default terminal width on `CliRunner`

Click tests that assert help, usage, or error output should not depend on the developer's or CI terminal width. `CliRunner.invoke` can already receive a `terminal_width` context extra, but test authors need a runner-level default so they do not need to pass it to every invocation.

### Required behavior

1. Add a new keyword parameter to `click.testing.CliRunner.__init__`:
   ```python
   CliRunner(
       charset: str = "utf-8",
       env: cabc.Mapping[str, str | None] | None = None,
       echo_stdin: bool = False,
       catch_exceptions: bool = True,
       capture: CaptureMode = "sys",
       terminal_width: int | None = None,
   ) -> None
   ```
2. The parameter is part of the existing public `click.testing.CliRunner` API. No new top-level `click` export is required.
3. Store the configured value on the runner as `runner.terminal_width` for introspection.
4. `terminal_width=None` preserves existing `CliRunner` behavior. It must not add a `terminal_width` context extra unless one is explicitly passed to `invoke`.
5. When a runner is constructed with `terminal_width=N` and `invoke` is called without a `terminal_width` extra, pass `N` to the command context.
6. An explicit `terminal_width` passed to `invoke` overrides the runner default.
7. A terminal width of `0` means "no practical wrapping" in tests. Whenever `CliRunner.invoke` is about to pass an integer `terminal_width` value of `0` from either the runner default or an explicit invoke extra, pass `1000000` to the command context instead.
8. `terminal_width` passed to `CliRunner.__init__` must be either `None` or a non-negative integer. `bool` values are not accepted. Otherwise, raise `ValueError` with exactly this message:
   ```text
   terminal_width must be None or a non-negative integer
   ```
9. The configured width must affect help text, usage text, and error output generated through Click's normal formatter.
10. Existing behavior for `CliRunner(terminal_width=None)` and for `CliRunner()` must remain unchanged.

### Output strings used by examples and tests

For a command that echoes `repr(click.get_current_context().terminal_width)`, expected outputs include `None\n`, `31\n`, `52\n`, and `1000000\n` for the corresponding configurations.

With `terminal_width=30`, normal help wrapping should be able to produce this wrapped help text fragment:
```text
Alpha beta gamma delta
  epsilon zeta eta theta.
```

With `terminal_width=30`, normal usage wrapping should be able to produce this usage fragment:
```text
Usage: cli 
           [OPTIONS] VERY_LONG
           _ARGUMENT_NAME
```

For a missing required option named `--very-long-required-option`, the error text must still include:
```text
Error: Missing option '--very-long-required-option'.
```

With `terminal_width=30`, error output usage should be able to include:
```text
Usage: cli 
           [OPTIONS]
```

### Examples

```python
import click
from click.testing import CliRunner

@click.command(help="Alpha beta gamma delta epsilon zeta eta theta.")
def cli():
    pass

runner = CliRunner(terminal_width=30)
result = runner.invoke(cli, ["--help"])
assert "Alpha beta gamma delta\n  epsilon zeta eta theta." in result.output
```

```python
import click
from click.testing import CliRunner

@click.command()
@click.pass_context
def cli(ctx):
    click.echo(ctx.terminal_width)

runner = CliRunner(terminal_width=31)
assert runner.terminal_width == 31
assert runner.invoke(cli).output == "31\n"
assert runner.invoke(cli, terminal_width=52).output == "52\n"
assert CliRunner(terminal_width=0).invoke(cli).output == "1000000\n"
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
