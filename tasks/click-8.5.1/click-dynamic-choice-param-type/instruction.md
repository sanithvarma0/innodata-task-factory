## Feature: context-aware dynamic choice parameter type

Plugin-based CLIs often need an option's valid choices to depend on already parsed context, installed plugins, or the current command state. Add a dynamic counterpart to `click.Choice` whose choices are computed from the current `Context` and `Parameter` whenever they are needed.

### Required public API

1. Add `class click.DynamicChoice(ParamType[_ValueT_co])`.
2. Export `DynamicChoice` from `click` and make it importable as both:
   - `click.DynamicChoice`
   - `from click import DynamicChoice`
3. Constructor signature:
   ```python
   click.DynamicChoice(
       choices: Callable[[Context | None, Parameter | None], Iterable[_ValueT_co]],
       case_sensitive: bool = True,
       name: str = "choice",
   ) -> None
   ```

### Required behavior

1. `choices` must be callable. If it is not callable, the constructor must raise `TypeError` with exactly this message:
   ```text
   choices must be callable
   ```
2. `DynamicChoice` must call `choices(ctx, param)` each time any of these methods needs the current choice list:
   - `convert`
   - `get_metavar`
   - `get_missing_message`
   - `shell_complete`
   - `to_info_dict`

   It must not cache the result between method calls.
3. Choice normalization for conversion must follow `click.Choice` rules:
   - if a choice is an `enum.Enum`, use `choice.name`; otherwise use `str(choice)`;
   - apply `ctx.token_normalize_func` when `ctx` is not `None` and a token normalizer is configured;
   - when `case_sensitive` is `False`, compare using case-folded values.
4. `convert(value, param, ctx)` must return the original object from the current iterable, not the normalized string.
5. If the callable returns duplicate normalized choices for the current `ctx` and `param`, `convert` must raise `click.BadParameter` with exactly this message:
   ```text
   duplicate dynamic choice: <choice>
   ```
   Here `<choice>` is the duplicate normalized choice string.
6. `get_metavar(param, ctx)` must always render the current normalized choices inside square brackets joined by `|`, for example:
   ```text
   [a|b|c]
   ```
   If the current iterable is empty, it must render exactly:
   ```text
   []
   ```
7. Invalid converted values must raise `click.BadParameter` with exactly this message format:
   ```text
   '<value>' is not one of '<choices>'.
   ```
   More precisely, format the invalid value with `repr(value)`, and format the current normalized choices the same way as `click.Choice`: join `repr(normalized_choice)` with `", "`. For example:
   ```text
   'z' is not one of 'a', 'b'.
   ```
8. `shell_complete(ctx, param, incomplete)` must return `click.shell_completion.CompletionItem` objects for current normalized choices whose normalized string starts with `incomplete`. Matching must respect `case_sensitive`; when `case_sensitive` is `False`, the comparison must be case-insensitive.
9. `to_info_dict()` must call the choices callable as `choices(None, None)` and return exactly this shape:
   ```python
   {
       "param_type": "dynamic_choice",
       "name": name,
       "case_sensitive": case_sensitive,
       "choices": [current choices as strings],
   }
   ```
   The strings in `"choices"` are produced from each current choice by using `choice.name` for `enum.Enum` values, otherwise `str(choice)`.
10. `get_missing_message(param, ctx)` must use the current normalized choices and return the same message style as `click.Choice`:
    ```text
    Choose from:
    	choice1,
    	choice2
    ```

### Examples

```python
import click

PLUGINS = {
    "image": ["resize", "crop"],
    "text": ["split", "join"],
}

@click.command()
@click.option("--plugin", default="image")
@click.option(
    "--action",
    type=click.DynamicChoice(lambda ctx, param: PLUGINS[ctx.params["plugin"]]),
)
def cli(plugin, action):
    click.echo(action)
```

```python
import click

choice = click.DynamicChoice(lambda ctx, param: ["Start", "Stop"], case_sensitive=False)
assert choice.convert("start", None, None) == "Start"
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
