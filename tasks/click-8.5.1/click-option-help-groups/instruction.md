## Feature: Group options into named help sections

Commands with many options are easier to scan when related options appear under headings such as `Authentication:`, `Output:`, or `Network:`. Click currently renders all visible options in one `Options:` section unless authors subclass `Command` or format help manually.

Implement option help groups with the following public API and behavior.

1. Public API
   1. `click.Option(..., help_group: str | None = None, **attrs) -> None`
      - Also available through `click.option(..., help_group=...)`, because decorator keyword arguments are forwarded to `Option`.
      - Store the value on the option as `option.help_group`.
   2. `click.Command(..., option_groups: collections.abc.Sequence[str] | None = None, **attrs) -> None`
      - Also available through `click.command(..., option_groups=...)`, because decorator keyword arguments are forwarded to `Command`.
      - Store the configured order on the command as `command.option_groups`.
   3. These names are available from the existing exports `click.Option` and `click.Command`; no new top-level symbol is required.

2. Help rendering behavior
   1. When no visible option has a non-empty `help_group`, help output must be byte-for-byte unchanged from the existing single `Options:` section behavior, even if `Command.option_groups` is provided.
   2. `help_group=None` and `help_group=""` are treated as ungrouped for help formatting.
   3. Visible ungrouped options are rendered in the standard `Options:` section.
   4. Visible options with the same non-empty `help_group` are rendered together in a section whose heading is exactly that string followed by Click's normal section colon, for example `Authentication:`, `Output:`, or `Network:`.
   5. Only sections that contain at least one visible option are rendered. For example, a hidden option with `help_group="Hidden"` must not cause `Hidden:` to be rendered.
   6. Section order is:
      1. `Options:` for ungrouped options, if any exist.
      2. Groups named by `Command.option_groups`, in that order, if they have visible options.
      3. Any remaining groups in first appearance order, based on normal command parameter declaration order.
   7. Options within each section preserve normal command parameter declaration order. For example, if `--username` is declared before `--password` and both have `help_group="Authentication"`, `--username` appears before `--password` in `Authentication:`.
   8. Hidden options are ignored for grouping and do not create their group section.
   9. The automatically generated help option is ungrouped unless the command overrides it with an explicit help option that has `help_group` set. Therefore, with a grouped `--verbose` option and the default help option, `Options:` contains `--help` and appears before `Output:`. If an explicit `--help` is declared with `help_group="Authentication"`, it appears under `Authentication:` and the default ungrouped help option is not added.
   10. Parsing, callbacks, option defaults, shell completion, error handling, and usage lines are unchanged by grouping.

3. Errors
   - Do not introduce any new validation errors for `help_group` or `option_groups`. Existing constructor and parsing errors must remain unchanged.

### Examples

```python
import click

@click.command(option_groups=["Output", "Authentication"])
@click.option("--token", help="API token.", help_group="Authentication")
@click.option("--format", "fmt", help="Output format.", help_group="Output")
@click.option("--debug", is_flag=True, help="Debug mode.")
def cli(token, fmt, debug):
    pass
```

Help section order is `Options:`, then `Output:`, then `Authentication:`. The `Options:` section contains ungrouped options such as `--debug` and the default `--help`; `Output:` contains `--format`; `Authentication:` contains `--token`.

```python
import click

@click.command(add_help_option=True)
@click.help_option("--help", help_group="Authentication")
def cli():
    pass
```

Because `--help` is explicitly declared with `help_group="Authentication"`, no default ungrouped help option is added. The help output contains `Authentication:` with `--help`, and does not contain `Options:` unless another ungrouped visible option exists.

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
