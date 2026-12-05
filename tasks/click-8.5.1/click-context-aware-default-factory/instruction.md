## Feature: Context-aware parameter default factories

Some defaults depend on the current `click.Context`, such as `ctx.obj`, `ctx.params` values that have already been processed, or `ctx.info_name`. Add a context-aware default factory so users do not need eager global state or awkward callbacks for these cases.

### Public API

1. Add a new constructor parameter accepted by all parameter classes:
   - `click.Parameter(..., default_factory: Callable[[click.Context], Any] | None = None, **attrs) -> None`
   - `click.Option(..., default_factory: Callable[[click.Context], Any] | None = None, **attrs) -> None`
   - `click.Argument(..., default_factory: Callable[[click.Context], Any] | None = None, **attrs) -> None`
2. `Parameter`, `Option`, and `Argument` continue to be exported from both `click` and `click.core`.

### Required behavior

1. Passing both `default_factory` and a user-supplied `default` raises `TypeError` with the exact message `default and default_factory are mutually exclusive`.
2. When no command-line, environment, prompt, or `default_map` value is available, `get_default(ctx, call=True)` calls `default_factory(ctx)` and uses its return value.
3. `get_default(ctx, call=False)` returns the `default_factory` callable itself without calling it.
4. A command-line value takes precedence over `default_factory` and prevents the factory from being called.
5. An environment value takes precedence over `default_factory` and prevents the factory from being called.
6. A prompted value takes precedence over `default_factory` and prevents the factory from being called.
7. A `default_map` value takes precedence over `default_factory` and prevents the factory from being called.
8. A value produced by `default_factory` has `ParameterSource.DEFAULT`.
9. Exceptions raised by `default_factory` propagate unchanged, including their original type and message, such as `factory boom`.
10. `Parameter.to_info_dict()` includes `"default_is_factory": True` when `default_factory` is set, and `"default_is_factory": False` otherwise.
11. `click.Argument` with `default_factory` and no explicit `required` is treated as not required, the same way an argument with `default` is not required.
12. Existing callable `default` behavior is unchanged: callable `default` values are still called with no arguments when `call=True`.

### Examples

```python
import click

@click.command(name="child")
@click.option("--prefix", default="before")
@click.option(
    "--value",
    default_factory=lambda ctx: f"{ctx.info_name}:{ctx.params['prefix']}:{ctx.obj['tag']}",
)
def cli(prefix, value):
    click.echo(value)

# Invoked with obj={"tag": "CTX"} and no arguments, this prints:
# child:before:CTX
```

```python
import click

@click.command()
@click.option("--name", default_factory=lambda ctx: "fallback")
@click.pass_context
def cli(ctx, name):
    click.echo(f"{name}:{ctx.get_parameter_source('name').name}")

# With no value from CLI, environment, prompt, or default_map, this prints:
# fallback:DEFAULT
# With a default_map value {"name": "from-map"}, this prints:
# from-map:DEFAULT_MAP
# With envvar value "from-env", this prints:
# from-env:ENVIRONMENT
# With command-line value "from-cli", this prints:
# from-cli:COMMANDLINE
```

Other observable strings used by this feature include `OPT=made`, `ARG=made-arg`, `prompted`, and `Name: prompted`.
