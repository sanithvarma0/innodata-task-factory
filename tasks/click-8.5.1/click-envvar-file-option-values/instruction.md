## Feature: read option values from `*_FILE` environment variables

Containerized applications commonly pass secrets by setting an environment variable to the path of a file containing the secret. Add first-class support for that convention for Click options, without requiring custom callbacks.

### Required public API

1. `click.Option(..., envvar_file: bool | str = False) -> None`
   - The value is stored on the option as `Option.envvar_file`.
   - The default attribute value must be exactly `False`.
2. `click.option(..., envvar_file: bool | str = False) -> Callable[[FC], FC]`
   - The decorator forwards `envvar_file` to `Option` like other option keyword arguments.
3. `Option.get_help_extra(ctx)` may include the optional key `"envvar_file": str` in the returned `OptionHelpExtra` mapping.
   - When `show_envvar=True` and an envvar-file variable can be derived or is explicitly configured, `Option.get_help_extra(ctx)` must include `"envvar_file"` with the exact envvar-file variable name that help will display.
   - For example, for `Option(["--secret"], envvar="APP_SECRET", envvar_file=True, show_envvar=True)`, `option.get_help_extra(ctx)["envvar_file"]` must be exactly `"APP_SECRET_FILE"`.
   - Do not add `envvar_file` to `Option.to_info_dict()` output.

### Required behavior

1. `envvar_file=False` is the default and preserves current behavior.
2. When `envvar_file=True`, each explicit `envvar` name, or an `auto_envvar_prefix`-derived name, also checks a companion variable named `"<ENVVAR>_FILE"`.
3. When `envvar_file` is a non-empty string, that exact environment variable name is checked for the file path instead of appending `"_FILE"`.
4. Value precedence is: command line value, normal envvar value, envvar-file value, `default_map`, default, prompt. A normal envvar wins over its file companion when both are set.
5. For multiple explicit envvar names, normal envvar lookup still uses the first non-empty normal envvar. If no normal envvar is set, envvar-file lookup checks the corresponding file variables in order.
6. If the file variable is set to an empty string, it is ignored as if unset.
7. For `envvar_file=True`, no file variable is checked if neither an explicit `envvar` nor an allowed `auto_envvar_prefix` name can be determined.
8. The file path is taken from the envvar-file variable. The file is read as text using the platform default encoding. Remove the trailing line ending if it is exactly one final `"\n"`, `"\r\n"`, or `"\r"`; preserve all other whitespace. A file containing `value \t\n\n` produces a value whose `repr` is exactly `"'value \\t\\n'"`.
9. If the file cannot be opened or read, `Option.consume_value` raises `BadParameter` for that option with this exact message template: `could not read environment file '<path>': <os error>`. In normal standalone CLI output, this appears after Click's option prefix, for example `Invalid value for '--secret': could not read environment file '<path>': <os error>`. The substring `could not read environment file` must be present.
10. When `show_envvar=True` and an envvar-file variable can be derived or is explicitly configured, help includes `env var file` immediately after `env var`. For example, with `envvar="APP_SECRET"` and `envvar_file=True`, help shows exactly `[env var: APP_SECRET; env var file: APP_SECRET_FILE]`.

### Usage examples

```python
@click.command()
@click.option("--secret", envvar="APP_SECRET", envvar_file=True, show_envvar=True)
def cli(secret):
    click.echo(secret)
```

If `APP_SECRET_FILE=/run/secrets/app-secret` and that file contains `from-file\n`, the option value is `from-file`. If `APP_SECRET=from-env` is also set, the option value is `from-env`; if `--secret from-cli` is passed, the option value is `from-cli`.

```python
@click.command(context_settings={"auto_envvar_prefix": "APP"})
@click.option("--token", envvar_file=True)
def cli(token):
    click.echo(token)
```

This checks `APP_TOKEN` first, then `APP_TOKEN_FILE`. A custom file variable such as `envvar_file="PASSWORD_PATH"` can provide a value like `custom-file`; an auto-prefix file can provide `auto-file`; if the file variable is empty then a `default_map` value such as `mapped` can still be used. With multiple envvars, a companion such as `FIRST_SECRET_FILE` can provide `first-file`. If no file variable can be derived, the option can still use a default such as `fallback`.

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
