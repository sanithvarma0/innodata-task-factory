## Feature: per-choice shell completion help for `click.Choice`

Choice values are often terse identifiers. Shell completion is more useful when each completed value can display a short description without requiring authors to replace `shell_complete` manually.

### Public API

1. Update the constructor signature exported as both `click.Choice` and `click.types.Choice`:

   ```python
   click.Choice(
       choices: Iterable[_ValueT],
       case_sensitive: bool = True,
       help: Mapping[object, str] | Callable[[object], str | None] | None = None,
   ) -> None
   ```

2. No new public classes, functions, exceptions, warnings, or error message strings are added.

### Required behavior

1. When `help` is `None`, existing Choice conversion, normalization, invalid-choice error messages, metavar formatting, shell completion values, and `Choice.to_info_dict()` output remain unchanged.
2. When `help` is a mapping, `Choice.shell_complete` sets each returned `CompletionItem.help` to `help.get(original_choice)` for that completed choice.
3. When `help` is a callable, `Choice.shell_complete` calls `help(original_choice)` for each completed choice and sets `CompletionItem.help` to the returned `str` or `None`.
4. The original choice object is used for mapping lookup and callable input, not the normalized display string used as the completion value.
5. Missing mapping entries produce `CompletionItem.help is None`.
6. Exceptions raised by a `help` callable propagate unchanged. Click must not catch, wrap, or replace them.
7. `Choice.to_info_dict()` behavior for the new `help` parameter is:
   - If `help` is a mapping, include a `"choice_help"` key whose value is a `dict[str, str]` built from the configured choices only: `{str(choice): help_value}` for each original choice that is present in the mapping and whose mapped help value is not `None`.
   - Choices missing from the mapping are omitted from this dict.
   - Mapping entries whose keys are not configured choices are ignored.
   - If `help` is callable, include a `"choice_help"` key with value `None`.
   - If `help` is `None`, do not add `"choice_help"`; the info dict remains unchanged for backward compatibility.

### Examples

```python
mode = click.Choice(
    ["dev", "prod"],
    help={"dev": "Use development settings", "prod": "Use production settings"},
)
items = mode.shell_complete(ctx, param, "p")
assert items[0].value == "prod"
assert items[0].help == "Use production settings"
```

```python
class Color(enum.Enum):
    RED = 1

choice = click.Choice([Color.RED], help={Color.RED: "Primary color"})
item = choice.shell_complete(ctx, param, "R")[0]
assert item.value == "RED"  # normalized display string
assert item.help == "Primary color"  # looked up using Color.RED
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
