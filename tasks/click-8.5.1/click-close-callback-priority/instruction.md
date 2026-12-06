## Feature: Prioritized context close callbacks

Extensions that register resources on a `click.Context` sometimes need one cleanup action to run before or after another. Add priorities to context teardown while preserving Click's existing last-in, first-out behavior by default.

### Required behavior

1. Add a keyword-only `priority` parameter to these public methods on `click.Context` (the same class exported as `click.core.Context`):
   - `click.Context.call_on_close(self, f: Callable[..., Any], *, priority: int = 0) -> Callable[..., Any]`
   - `click.Context.with_resource(self, context_manager: AbstractContextManager[V], *, priority: int = 0) -> V`
2. `priority` defaults to `0` for both methods.
3. `priority` must be exactly an `int`. `bool` is not accepted. If `priority` is not exactly an `int`, both methods must raise `TypeError` with the exact message `priority must be an int`.
4. `with_resource` must validate `priority` before entering the context manager.
5. When every callback and resource has `priority=0`, close order is unchanged: callbacks and resources close in last-in, first-out order.
6. Callbacks and resources with a higher priority number run before callbacks and resources with a lower priority number.
7. Callbacks and resources with the same priority run in last-in, first-out order.
8. `with_resource` registers the context manager's `__exit__` callback using the given priority and returns the value from `__enter__`, as before.
9. Return values from close callbacks are ignored, as before.
10. If a close callback raises, remaining callbacks and resources are still attempted using the same priority and LIFO ordering rules. The close operation must propagate or suppress exceptions according to `contextlib.ExitStack` semantics.
11. Existing behavior unrelated to context close callback ordering must remain unchanged.

### Examples

```python
@click.command()
@click.pass_context
def cli(ctx):
    ctx.call_on_close(lambda: click.echo("low"), priority=-10)
    ctx.call_on_close(lambda: click.echo("high"), priority=10)
    click.echo("body")

# Output at teardown:
# body
# high
# low
```

```python
with click.Context(click.Command("demo")) as ctx:
    value = ctx.with_resource(open_resource(), priority=5)
    ctx.call_on_close(lambda: cleanup_metrics(), priority=20)
# cleanup_metrics runs before open_resource().__exit__.
```

---
Grading note: only your changes inside `src/click/` are kept for grading. Changes anywhere else (tests, configuration, installed packages) are discarded before the tests run.
