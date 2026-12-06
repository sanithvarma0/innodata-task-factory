# Feature: Customizable error message prefix

Some applications want errors to use project-specific language, localization, or severity labels such as `Fatal` instead of Click's default `Error`. Add a context-level setting and per-call override for exception display without requiring applications to replace Click's exception handling.

## Required behavior

1. Add `error_prefix` to `click.Context` with this public signature: `click.Context(..., error_prefix: str | None = None, **attrs) -> None`.
2. Store the effective value as `Context.error_prefix`. If `error_prefix` is `None` and a parent context exists, inherit `parent.error_prefix`; otherwise store the constructor value. A non-empty string and the empty string `""` are explicit values and must not be replaced by a parent value.
3. `Context.to_info_dict()` must include an `"error_prefix"` key when the effective value stored on the context is not `None`, including when it is the empty string `""`. When the effective value is `None`, omit the key so the default info dict remains unchanged.
4. Change `click.ClickException.show` to this public signature: `click.ClickException.show(self, file: IO[Any] | None = None, prefix: str | None = None) -> None`.
5. Change `click.UsageError.show` to this public signature: `click.UsageError.show(self, file: IO[Any] | None = None, prefix: str | None = None) -> None`.
6. With `error_prefix=None` and `prefix=None`, all existing exception output is unchanged and uses `Error`. For example, `click.FileError("x", "denied").show(file, prefix=None)` writes exactly `Error: Could not open file 'x': denied\n`.
7. For `UsageError` and subclasses that have a `Context` whose `error_prefix` is a non-empty string, standalone `Command.main` output uses that prefix after the usage and help-hint block. For a missing option, the output must end with `Fatal: Missing option '--name'.\n` when `error_prefix` is `"Fatal"`.
8. Standalone usage errors must preserve Click's existing exit-code behavior. In particular, missing required option errors must exit with code `2`.
9. Passing `prefix` to `ClickException.show` or `UsageError.show` overrides both the default `Error` label and `ctx.error_prefix`. For example, with a context whose `error_prefix` is `"Fatal"`, calling `UsageError("broken", ctx).show(file, prefix="Warning")` writes an error line `Warning: broken\n`.
10. If the selected prefix is the empty string `""`, write only the formatted exception message, with no prefix and no colon, followed by a newline. For example, `click.FileError("x", "denied").show(file, prefix="")` writes exactly `Could not open file 'x': denied\n`.
11. `ClickException.show(prefix="Fatal")` writes `Fatal: <message>\n` for non-usage exceptions such as `FileError`; for `click.FileError("x", "denied")`, the exact output is `Fatal: Could not open file 'x': denied\n`.
12. `NoArgsIsHelpError` continues to show the help page, exits with code `2`, and does not add an error prefix, even when `ctx.error_prefix` is set. In this case output must not contain `Fatal:` or `Error:`.
13. The usage and help-hint block for `UsageError.show` remains unchanged. For a command named `cli`, the default block is `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n`.
14. Exact standalone missing-option output examples for a command named `cli` with required option `--name`:
    - With `error_prefix="Fatal"`: `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nFatal: Missing option '--name'.\n`
    - With `error_prefix=""`: `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nMissing option '--name'.\n`
15. Exact explicit-override `UsageError.show` output for `UsageError("broken", ctx)` on a command named `cli`, where `ctx.error_prefix` is `"Fatal"` and `prefix="Warning"`: `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nWarning: broken\n`.

## Usage examples

```python
@click.command(context_settings={"error_prefix": "Fatal"})
@click.option("--name", required=True)
def cli(name):
    pass

# `$ cli` prints and exits with code 2:
# Usage: cli [OPTIONS]
# Try 'cli --help' for help.
#
# Fatal: Missing option '--name'.
```

```python
err = click.FileError("config.toml", "permission denied")
err.show(prefix="")  # writes: Could not open file 'config.toml': permission denied
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
