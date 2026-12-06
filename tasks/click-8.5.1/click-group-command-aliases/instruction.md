## Feature: command aliases for groups

Applications with subcommands often want short or compatibility aliases, such as `co` for `checkout`, without registering duplicate `Command` objects. Add first-class aliases to `click.Group` so dispatch, help, and shell completion share one canonical command identity.

### Required behavior

1. Add an `aliases` parameter to `click.Group`:
   ```python
   click.Group(..., aliases: collections.abc.Mapping[str, str] | None = None, **attrs) -> None
   ```
   It maps an alias token to a canonical command name. Aliases passed to the constructor are stored as given, so decorator-style groups can declare aliases before their subcommands are attached.
2. Add `click.Group.add_alias(self, alias: str, command_name: str) -> None`.
   - The target command must already be registered at the time `add_alias` is called.
   - If `alias` already names a registered command, raise `ValueError` with exactly `Alias '<alias>' conflicts with an existing command.` For example, `Alias 'checkout' conflicts with an existing command.`
   - If `command_name` is not registered, raise `ValueError` with exactly `Alias '<alias>' points to unknown command '<command_name>'.` For example, `Alias 'co' points to unknown command 'checkout'.`
3. Add `click.Group.list_aliases(self, ctx: click.Context) -> dict[str, str]`, returning the group aliases as a plain `dict` mapping alias to canonical command name, for example `{'co': 'checkout'}`.
4. Invoking a group with an alias dispatches to the aliased command and passes through all remaining arguments unchanged. For example, invoking `tool co --flag a b` for alias `co -> checkout` should run `checkout` as if `tool checkout --flag a b` was used, producing `checkout flag=True args=a,b`.
5. During alias dispatch, `ctx.invoked_subcommand` on the group context is set to the canonical command name, not the alias token. For alias `co -> checkout`, it is `checkout`, so a group callback can print `invoked=checkout`.
6. A real command name always takes precedence over an alias with the same spelling. If an alias `co -> checkout` exists and a real command named `co` is later registered, invoking `co` must run the real command, for example printing `real co`.
7. `Group.list_commands(ctx)` must not include aliases. The normal Commands help section is unchanged unless a project explicitly documents aliases itself. For a real command `commit` and alias `ci -> commit`, `commit` is listed and `ci` is not listed as a command.
8. Shell completion for a group includes aliases that match the incomplete word. Alias completion items must use `CompletionItem.help` equal to exactly `Alias for '<command_name>'`, for example `Alias for 'checkout'` for alias `co -> checkout`. If an alias points to a hidden or unknown command, it is omitted from completion.

### Examples

```python
import click

@click.group(aliases={"co": "checkout"})
def tool():
    pass

@tool.command()
@click.option("--flag", is_flag=True)
@click.argument("args", nargs=-1)
def checkout(flag, args):
    click.echo(f"checkout flag={flag} args={','.join(args)}")

# $ tool co --flag a b
# checkout flag=True args=a,b
```

```python
import click

cli = click.Group()
cli.add_command(click.Command("checkout"))
cli.add_alias("co", "checkout")

# Completion for incomplete word "c" includes value "co" with help:
# Alias for 'checkout'
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
