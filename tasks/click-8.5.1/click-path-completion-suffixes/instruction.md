## Feature: file suffix metadata for `click.Path` and `click.File` completion

Commands that accept only specific file formats should be able to advertise filename suffix filters to shell completion integrations without replacing Click's built-in `Path` or `File` parameter types. The suffixes are completion metadata only; they must not change validation or conversion behavior.

### Required behavior

1. Add a `suffixes` parameter to the existing `click.Path` / `click.types.Path` constructor:
   ```python
   click.Path(
       exists: bool = False,
       file_okay: bool = True,
       dir_okay: bool = True,
       writable: bool = False,
       readable: bool = True,
       resolve_path: bool = False,
       allow_dash: bool = False,
       path_type: type[_PathT_co] | None = None,
       executable: bool = False,
       suffixes: str | cabc.Sequence[str] | None = None,
   ) -> None
   ```
2. Add a keyword-only `suffixes` parameter to the existing `click.File` / `click.types.File` constructor:
   ```python
   click.File(
       mode: str = "r",
       encoding: str | None = None,
       errors: str | None = "strict",
       lazy: bool | None = None,
       atomic: bool = False,
       *,
       suffixes: str | cabc.Sequence[str] | None = None,
   ) -> None
   ```
3. `suffixes=None` preserves existing `Path` and `File` completion behavior. `Path()` and `File()` continue to complete with item type `"file"`; `Path(file_okay=False)` continues to complete with item type `"dir"`.
4. A string suffix is normalized to a one-item tuple. A sequence is normalized to a tuple preserving order, for example `( ".pyi", ".py", ".json" )` becomes `( ".pyi", ".py", ".json" )`.
5. Each suffix must be a non-empty string starting with `"."`. Invalid examples include `"py"`, `""`, `"txt"`, `1`, and `b".py"`. Otherwise the constructor raises `TypeError` with exactly this message:
   ```text
   suffixes must contain strings starting with '.'
   ```
6. When `suffixes` is configured, `Path.shell_complete` and `File.shell_complete` return a list containing exactly one `click.shell_completion.CompletionItem` whose `type` is `"file"` and whose `suffixes` extra metadata value is the normalized tuple. For example, completing `"src/"` with `suffixes=".py"` produces an item with `item.value == "src/"`, `item.type == "file"`, and `item.suffixes == (".py",)`. This applies to `Path` even if its other flags would otherwise have produced `"dir"` completion.
7. Suffixes are completion metadata only. `Path.convert` and `File.convert` must not reject paths with other suffixes, such as accepting `"data.bin"` while configured with `".txt"` and reading `"content"` from that file.
8. `Path.to_info_dict()` and `File.to_info_dict()` include a `"suffixes"` key only when suffixes are configured. The value is the normalized tuple of strings. When `suffixes=None`, the info dict stays backward compatible and does not include a `"suffixes"` key.
9. Existing shell formatters that do not understand suffix metadata still receive a normal file completion marker and remain backward compatible. Formatting a file completion item with value `"ab"` and suffixes metadata through existing Bash or Fish formatting still produces exactly:
   ```text
   file,ab
   ```
10. No new public top-level names are required.

### Examples

```python
import click

@click.command()
@click.argument("source", type=click.Path(suffixes=(".py", ".pyi")))
def check(source: str) -> None:
    click.echo(source)
```

```python
file_type = click.File(suffixes=".json")
items = file_type.shell_complete(ctx, param, "config")
assert items[0].type == "file"
assert items[0].suffixes == (".json",)
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
