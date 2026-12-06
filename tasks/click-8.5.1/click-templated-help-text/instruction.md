## Feature: opt-in placeholders for command help and epilog text

CLI authors sometimes include examples in `help` or `epilog` text and want those examples to show the actual invocation path, whether the application was launched as a console script, through `python -m`, or as a nested subcommand. Add an opt-in old-style percent-mapping template pass for command help text and epilog text.

### Required behavior

1. Add these public keyword arguments to `click.Command.__init__` and therefore to `click.Group`:
   - `help_template: bool = False`
   - `help_template_vars: Mapping[str, object] | Callable[[Context], Mapping[str, object]] | None = None`
2. `click.command` and `click.group` must accept the same keyword arguments and pass them to the created command or group. Group shortcut decorators such as `Group.command(...)` and `Group.group(...)` must work through the existing decorator forwarding.
3. `help_template=False` is the default. With the default, help and epilog rendering must keep all existing behavior, including preserving literal percent signs and placeholder-looking text such as `%(prog)s`. For example, `Keep %(prog)s and 100% done.` must render literally as `Keep %(prog)s and 100% done.`
4. When `help_template=True`, apply old-style percent mapping substitution (`text % mapping`) to the command `help` text and `epilog` text before Click wraps or otherwise formats the text.
5. The built-in template mapping contains these keys:
   - `prog`: `ctx.command_path`
   - `command_path`: `ctx.command_path`
   - `info_name`: `ctx.info_name or ""`
6. If `help_template_vars` is a mapping, its keys extend or override the built-in mapping.
7. If `help_template_vars` is callable, call it with the current `Context`. It must be called exactly once per full help render, even when both `help` and `epilog` use template variables. The mapping it returns extends or overrides the built-in mapping.
8. With `help_template=True`, a literal percent sign must be written as `%%`. For example, `Done 100%% for %(prog)s.` can render as `Done 100% for cli.`
9. If formatting fails because a placeholder is missing or invalid, `get_help` must raise `click.UsageError` with this exact message format: `Could not format help template: <reason>`. In standalone CLI output, Click will display this with its normal prefix, for example `Error: Could not format help template: 'missing'` or `Error: Could not format help template: incomplete format`.
10. Templating is applied before Click's existing `\b` and `\f` help control markers are processed. For example, a missing placeholder after a form-feed marker still raises `Error: Could not format help template: 'missing'`.
11. The following rendered lines are representative of the expected behavior:
    - `Run python -m pkg as python -m pkg.`
    - `Examples: python -m pkg --help`
    - `Example: tool run --help`
    - `Use OVERRIDE VALUE.`
    - `H 1.`
    - `E 1.`

### Usage examples

```python
import click

@click.command(
    help="Run %(command_path)s with FILE.",
    epilog="Example: %(prog)s --help",
    help_template=True,
)
def cli():
    pass
```

```python
import click

@click.command(
    help="Open %(url)s with %(command_path)s.",
    help_template=True,
    help_template_vars=lambda ctx: {"url": "https://example.test"},
)
def cli():
    pass
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
