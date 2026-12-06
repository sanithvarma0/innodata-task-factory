## Feature: customize prompt text construction

Applications with strict UX requirements need to change how defaults and choices appear in prompts without monkeypatching Click internals. Add a public formatter hook for prompt text construction.

### Required behavior

1. Add a public type alias exported as `click.PromptFormatter`:
   ```python
   type click.PromptFormatter = Callable[[str, str, bool | str, Any | None, bool, ParamType[Any] | None], str]
   ```
2. Extend `click.prompt` with this public signature addition, defaulting to `None`:
   ```python
   click.prompt(..., prompt_formatter: PromptFormatter | None = None) -> V
   ```
   Passing `prompt_formatter=None` must preserve Click's current prompt text exactly, including output such as `Name [Bob]: `.
3. When `prompt_formatter` is provided to `click.prompt`, validate it before reading input. If it is not callable and not `None`, raise `TypeError` with exactly:
   ```text
   prompt_formatter must be callable
   ```
4. For each prompt display, call the formatter as:
   ```python
   prompt_formatter(text, prompt_suffix, show_default, default, show_choices, type)
   ```
   It must return the complete prompt string to write to the terminal.
5. If the formatter returns a non-string value, raise `TypeError` with exactly:
   ```text
   prompt_formatter must return a string
   ```
6. The formatter is called for each prompt attempt, including retries after invalid input. For example, a stateful formatter may display `Attempt 1: ` for the first prompt and `Attempt 2: ` after a validation error.
7. `confirmation_prompt` continues to work with custom formatting. The confirmation prompt must also be constructed through the formatter. For the default confirmation text, this allows output such as `<Repeat for confirmation> `.
8. Existing prompt behavior is unchanged except for display construction: default values, type conversion, confirmation matching, and abort behavior are unchanged. For example, accepting the default can still produce a result such as `value=vanilla`, and a confirmation prompt can still produce `result=one`.
9. `hide_input`, `err`, and color stripping continue to operate on the formatter's returned text exactly as they do for Click's built-in prompt text. For example, a styled returned prompt should be stripped when color is disabled, so output contains `Name: ` and not ANSI escape sequences such as `\x1b[`.
10. Extend `click.Option` with this public constructor parameter, defaulting to `None`:
    ```python
    click.Option(..., prompt_formatter: PromptFormatter | None = None) -> None
    ```
    For non-boolean prompted options, `Option.prompt_for_value` must pass this through to `click.prompt`. This enables formatted option prompts such as `OPTION Name >>> ` while preserving the parsed value, e.g. `name=Ada`.

### Examples

```python
import click


def compact(text, suffix, show_default, default, show_choices, type):
    return f"{text}? "

value = click.prompt("Name", prompt_formatter=compact)
```

```python
import click

@click.command()
@click.option(
    "--name",
    prompt=True,
    prompt_formatter=lambda text, suffix, show_default, default, show_choices, type: (
        f"OPTION {text} >>> "
    ),
)
def cli(name):
    click.echo(f"name={name}")
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
