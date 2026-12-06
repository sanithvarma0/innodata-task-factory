## Feature: split repeatable option values with a separator

Users often expect list-style options to accept comma-separated values instead of requiring the same option to be repeated many times. Add a separator-based syntax for repeatable options without enabling ambiguous `nargs=-1` option parsing.

### Required behavior

1. Add a new public keyword parameter to `click.Option.__init__`:
   ```python
   click.Option.__init__(..., separator: str | None = None, ...) -> None
   ```
   This is available through `click.Option` and through decorators such as `click.option(..., separator=",")`.
2. Store the configured value on each option instance as a public attribute named `separator`. For example, `click.Option(["--item"], multiple=True, separator=",").separator` is `","`.
3. `separator=None` preserves existing option parsing. For example, a repeatable option receiving `--item a,b --item c` produces `("a,b", "c")`.
4. If `separator` is not `None`, it must be a single non-whitespace character. Otherwise `Option.__init__` raises `TypeError` with exactly this message:
   ```text
   separator must be a single non-whitespace character
   ```
5. `separator` is only valid for options with `multiple=True`, `nargs=1`, and `is_flag=False`. Otherwise `Option.__init__` raises `TypeError` with exactly this message:
   ```text
   separator is only supported for options with multiple=True and nargs=1
   ```
6. When configured, each command-line occurrence of the option is split on the separator before type conversion, and all converted items are concatenated into the final tuple.
7. Empty fields are preserved and passed to the option type. For example, `--item a,,b` with `type=str` produces `("a", "", "b")`. With `type=int`, this fails through the normal integer conversion path, including the normal error text:
   ```text
   Invalid value for '--item': '' is not a valid integer.
   ```
8. Environment variable values for the option are split with the same separator instead of the type's `split_envvar_value` when `separator` is configured.
9. Defaults that are already sequences are not split. String defaults are split using the separator.

### Examples

```python
@click.command()
@click.option("--item", multiple=True, separator=",")
def cli(item):
    click.echo(repr(item))

# $ cli --item a,b --item c
# ('a', 'b', 'c')
```

```python
@click.command()
@click.option("--number", multiple=True, type=int, separator=",")
def cli(number):
    click.echo(sum(number))

# $ cli --number 1,2 --number 3
# 6
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
