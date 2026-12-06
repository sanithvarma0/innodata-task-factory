## Feature: Declarative mutually exclusive options

CLI authors often need to reject combinations such as `--json` with `--yaml` or `--verbose` with `--quiet`. Add a declarative option constraint so authors can express these relationships without writing callbacks that inspect `ctx.params`.

### Public API

1. Add a keyword-only-style constructor parameter accepted by `click.Option`:
   ```python
   click.Option(
       param_decls: collections.abc.Sequence[str] | None = None,
       ...,
       mutually_exclusive: collections.abc.Sequence[str] | None = None,
       **attrs,
   ) -> None
   ```
   The default is `None`. Store the relationship on the option. `None` means no mutually exclusive options.

2. Add the same keyword to `click.option`, exported from `click.decorators` and available as `click.option`:
   ```python
   click.option(
       *param_decls: str,
       cls: type[click.Option] | None = None,
       mutually_exclusive: collections.abc.Sequence[str] | None = None,
       **attrs,
   ) -> Callable[[FC], FC]
   ```
   The default is `None`. When provided, forward it to the option class constructor.

### Required behavior

1. Each `mutually_exclusive` entry may refer to another option on the same command by internal parameter name, such as `"quiet"`, or by one of its option declarations, such as `"--quiet"` or `"-q"`.

2. Defaults and `default_map` values do not make an option count as provided for this check.

3. Values from the command line, environment variables, and prompts count as provided for this check. This includes explicit false values from flag pairs, such as `--no-color`.

4. If this option and a mutually exclusive option are both provided, parsing must raise `click.UsageError` with the exact message:
   ```text
   Options '<first>' and '<second>' are mutually exclusive.
   ```
   Each displayed option name uses the option's primary long declaration when available, otherwise its first declaration.

5. If more than two conflicting options are provided, the error reports the first conflicting pair in command parameter declaration order.

6. The relationship is symmetric. Declaring `mutually_exclusive=["bar"]` on `--foo` is enough to reject `--foo` together with `--bar`; `--bar` does not need to declare the inverse.

7. If an entry cannot be matched to any option on the command, command construction must raise `TypeError` with the exact message:
   ```text
   Option '<option>' declares unknown mutually exclusive option '<entry>'.
   ```
   Here `<option>` is the declaring option's internal parameter name and `<entry>` is the unmatched entry exactly as provided.

8. The following are examples of exact error messages this feature must be able to produce:
   ```text
   Options '--bar' and '--foo' are mutually exclusive.
   Options '--quiet' and '--verbose' are mutually exclusive.
   Options '--json' and '--yaml' are mutually exclusive.
   Options '--secret' and '--token' are mutually exclusive.
   Options '--color' and '--json' are mutually exclusive.
   Options '--one' and '--three' are mutually exclusive.
   Option 'foo' declares unknown mutually exclusive option 'missing'.
   ```

### Examples

```python
@click.command()
@click.option("--json", "fmt", flag_value="json", mutually_exclusive=["yaml"])
@click.option("--yaml", "fmt", flag_value="yaml")
def cli(fmt):
    click.echo(fmt)
```

Invoking `cli --json --yaml` fails with:

```text
Options '--json' and '--yaml' are mutually exclusive.
```

```python
@click.command()
@click.option("--verbose", is_flag=True, mutually_exclusive=["--quiet"])
@click.option("-q", "--quiet", is_flag=True)
def cli(verbose, quiet):
    ...
```

The relationship is symmetric, so `cli --quiet --verbose` fails even though only `--verbose` declares the constraint.

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
