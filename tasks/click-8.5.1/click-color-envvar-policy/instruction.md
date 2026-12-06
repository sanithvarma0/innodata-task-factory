## Feature: opt-in FORCE_COLOR and NO_COLOR support

Build and CI systems often capture output in non-TTY logs while still supporting ANSI color. Add an opt-in policy on `click.Context` so applications can choose to honor the common `NO_COLOR` and `FORCE_COLOR` environment variables without changing Click's existing default behavior.

### Public API

Add a keyword parameter to `click.Context`:

```python
click.Context(..., color_envvar_policy: Literal["ignore", "standard"] = "ignore") -> None
```

The effective value must also be available as `ctx.color_envvar_policy`.

### Required behavior

1. `color_envvar_policy="ignore"` is the default and preserves all current color detection behavior.
2. Only the values `"ignore"` and `"standard"` are accepted. Any other value raises `ValueError` with exactly this message:
   ```text
   color_envvar_policy must be 'ignore' or 'standard'
   ```
3. When `color_envvar_policy="standard"` and an `echo`, `secho`, style-aware `prompt`, `confirm`, `progressbar`, or help render operation passes `color=None`, a non-empty `NO_COLOR` environment variable resolves color to `False`.
4. When `color_envvar_policy="standard"`, `color=None`, `NO_COLOR` is unset or empty, and `FORCE_COLOR` is non-empty, color resolves to `True`.
5. `NO_COLOR` takes precedence over `FORCE_COLOR` when both are non-empty.
6. An explicit `color=True` or `color=False` argument to `echo`, `secho`, `prompt`, `confirm`, `progressbar`, or `Command.main` is never overridden by `NO_COLOR` or `FORCE_COLOR`.
7. Empty strings for `NO_COLOR` and `FORCE_COLOR` are ignored.
8. The policy is inherited by child `Context` objects unless explicitly overridden in context settings.
9. The environment variable values are not parsed. Any value other than the empty string is considered non-empty.

### Examples

```python
@click.command(context_settings={"color_envvar_policy": "standard"})
def cli():
    click.secho("ok", fg="green")

# FORCE_COLOR=1 cli  -> "\x1b[32mok\x1b[0m\n" even when stdout is not a TTY.
# NO_COLOR=1 cli     -> "ok\n" when color was not explicit.
```

```python
@click.group(context_settings={"color_envvar_policy": "standard"})
def cli():
    pass

@cli.command()
def inherited():
    click.secho("child", fg="green")

@cli.command(context_settings={"color_envvar_policy": "ignore"})
def overridden():
    click.secho("child", fg="green")

# FORCE_COLOR=1 cli inherited  -> "\x1b[32mchild\x1b[0m\n"
# FORCE_COLOR=1 cli overridden -> "child\n"
```

Additional expected output forms under `color_envvar_policy="standard"` include `"stop\n"` when both `NO_COLOR` and `FORCE_COLOR` are non-empty, `"tty\n"` when both variables are empty strings, `"\x1b[33mkeep\x1b[0m\n"` for an explicit `color=True`, `"plain\n"` for an explicit `Command.main(color=False)`, `"\x1b[35mColored help\x1b[0m"` for styled help with `FORCE_COLOR`, and `"\x1b[31mName\x1b[0m: Ada\n"` for a styled prompt with `FORCE_COLOR`.

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
