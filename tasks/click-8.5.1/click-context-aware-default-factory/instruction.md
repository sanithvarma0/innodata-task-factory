## Feature: context-aware parameter default factories

Some defaults depend on the current `click.Context`, for example `ctx.obj`, `ctx.params` that have already been processed, or `ctx.info_name`. Add a context-aware default factory so users do not need eager global state or awkward callbacks.

### Required behavior

1. Add a new constructor parameter accepted by parameters and their subclasses:
   - `click.Parameter(..., default_factory: Callable[[click.Context], Any] | None = None, **attrs) -> None`
   - `click.Option(..., default_factory: Callable[[click.Context], Any] | None = None, **attrs) -> None`
   - `click.Argument(..., default_factory: Callable[[click.Context], Any] | None = None, **attrs) -> None`
   `Parameter`, `Option`, and `Argument` are available from both `click` and `click.core` as before.
2. `default_factory` is mutually exclusive with a user-supplied `default`, including `default=None`. Passing both must raise `TypeError` with exactly this message: `default and default_factory are mutually exclusive`.
3. When no command-line, environment, or `Context.default_map` value is available, `Parameter.get_default(ctx, call=True)` must call `default_factory(ctx)` and use its return value.
4. `Parameter.get_default(ctx, call=False)` must return the `default_factory` callable itself without calling it.
5. A `Context.default_map` value takes precedence over `default_factory`. If a default map contains a value for the parameter, the factory must not be called, and the parameter source must remain `click.ParameterSource.DEFAULT_MAP`.
6. Command-line values and environment values take precedence over `default_factory`; if either is used, the factory must not be called.
7. A value produced by `default_factory` has `click.ParameterSource.DEFAULT`.
8. Exceptions raised by `default_factory` must propagate unchanged.
9. For `click.Argument`, a `default_factory` counts as a default for automatic `required` detection, so an argument with a factory and no explicit `required=True` is optional.

### Examples

```python
import click

@click.command()
@click.option("--base", default="B")
@click.option("--value", default_factory=lambda ctx: f"{ctx.info_name}:{ctx.obj['prefix']}:{ctx.params['base']}")
def cli(base, value):
    click.echo(value)

# Invoked as program name "tool" with obj={"prefix": "P"} and no arguments,
# this prints: tool:P:B
```

```python
import click

param = click.Option(["--value"], default_factory=lambda ctx: "made")
ctx = click.Context(click.Command("cmd", params=[param]))

assert param.get_default(ctx, call=False) is param.default_factory
assert param.get_default(ctx) == "made"
```

A `default_map` value such as `{"value": "map"}` produces `map`, has parameter source `click.ParameterSource.DEFAULT_MAP`, and prevents the factory from running. A command-line value such as `cli`, an environment value such as `env`, and an argument factory that derives `CLI` from `ctx.info_name` are all supported.

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
