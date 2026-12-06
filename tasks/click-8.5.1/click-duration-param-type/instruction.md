## Feature: built-in duration parameter type

CLI authors commonly need options such as `--timeout` or `--interval` to accept human-readable durations. Add a built-in Click parameter type that converts values like `30s`, `5m`, and `1h30m` to `datetime.timedelta`.

### Required behavior

1. Add `class click.Duration(click.ParamType[datetime.timedelta])` with signature `def __init__(self, allow_negative: bool = False) -> None`.
   - The class must also be available as `click.types.Duration`.
2. Add singleton `click.DURATION: click.Duration`.
   - The singleton must also be available as `click.types.DURATION`.
3. `Duration.name` must be exactly `"duration"`.
4. `Duration.get_metavar(param, ctx)` must return exactly `"DURATION"`. In command help, an option using this type is shown with `DURATION`, for example `--timeout DURATION`.
5. `Duration.convert(value, param, ctx)` must return `datetime.timedelta` values unchanged.
6. `Duration.convert(value, param, ctx)` must accept `int` and `float` inputs as a number of seconds and return `datetime.timedelta(seconds=value)`.
7. String inputs must be accepted in these forms:
   - A bare integer or decimal number of seconds, such as `"30"`, `"2.5"`, or `".5"`.
   - One or more number/unit parts using units `d`, `h`, `m`, `s`, `ms`, and `us`.
   - Whitespace may appear between parts, but not between a number and its unit.
8. Multiple string parts are added together. Duplicate units are allowed, and order is not significant: `"1h 30m"`, `"30m1h"`, and `"90m"` all produce the same `datetime.timedelta`.
9. A leading `-` is accepted only when `allow_negative=True`.
   - When a negative string or negative numeric input is provided and `allow_negative=False`, conversion must fail with `click.BadParameter`.
   - The failure message must contain exactly `negative durations are not allowed`.
   - The raw `BadParameter.message` for `"-1s"` must be exactly `"'-1s' is not a valid duration: negative durations are not allowed."`.
10. Invalid string inputs must fail with `click.BadParameter` when the value is an empty string, has an unknown unit, has a missing number, has whitespace between a number and its unit, or has trailing junk.
    - The failure message must contain exactly `is not a valid duration. Use numbers with units: d, h, m, s, ms, us.`.
    - The invalid-value message format must be exactly `"'<value>' is not a valid duration. Use numbers with units: d, h, m, s, ms, us."`, where `<value>` is the invalid input as formatted with `repr` without the outer double quotes.

### Examples

```python
import datetime
import click

@click.command()
@click.option("--timeout", type=click.DURATION)
def cli(timeout: datetime.timedelta) -> None:
    click.echo(int(timeout.total_seconds()))

# $ cli --timeout 1m30s
# 90
```

```python
import click

value = click.Duration(allow_negative=True).convert("-1h30m", None, None)
assert value.total_seconds() == -5400
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
