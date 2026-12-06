def test_default_priority_zero_preserves_lifo_order():
    import click

    ctx = click.Context(click.Command("cli"))
    order = []

    ctx.call_on_close(lambda: order.append(1), priority=0)
    ctx.call_on_close(lambda: order.append(2), priority=0)
    ctx.call_on_close(lambda: order.append(3), priority=0)

    ctx.close()

    assert order == [3, 2, 1]


def test_higher_priority_callbacks_run_first():
    import click

    ctx = click.Context(click.Command("cli"))
    order = []

    ctx.call_on_close(lambda: order.append(-10), priority=-10)
    ctx.call_on_close(lambda: order.append(0), priority=0)
    ctx.call_on_close(lambda: order.append(10), priority=10)

    ctx.close()

    assert order == [10, 0, -10]


def test_same_priority_uses_lifo_order():
    import click

    ctx = click.Context(click.Command("cli"))
    order = []

    ctx.call_on_close(lambda: order.append(1), priority=7)
    ctx.call_on_close(lambda: order.append(2), priority=7)
    ctx.call_on_close(lambda: order.append(3), priority=7)

    ctx.close()

    assert order == [3, 2, 1]


def test_with_resource_uses_priority_and_returns_enter_value():
    import click

    class Resource:
        def __init__(self, enter_marker, exit_marker, value, events):
            self.enter_marker = enter_marker
            self.exit_marker = exit_marker
            self.value = value
            self.events = events

        def __enter__(self):
            self.events.append(self.enter_marker)
            return self.value

        def __exit__(self, exc_type, exc_value, tb):
            self.events.append(self.exit_marker)
            return None

    ctx = click.Context(click.Command("cli"))
    events = []
    low_value = object()
    high_value = object()

    assert ctx.with_resource(Resource(1, -1, low_value, events), priority=0) is low_value
    assert ctx.with_resource(Resource(2, -2, high_value, events), priority=5) is high_value

    ctx.close()

    assert events == [1, 2, -2, -1]


def test_call_on_close_rejects_non_int_priority():
    import pytest
    import click

    ctx = click.Context(click.Command("cli"))

    with pytest.raises(TypeError, match="^priority must be an int$"):
        ctx.call_on_close(lambda: None, priority=object())


def test_call_on_close_rejects_bool_priority():
    import pytest
    import click

    ctx = click.Context(click.Command("cli"))

    with pytest.raises(TypeError, match="^priority must be an int$"):
        ctx.call_on_close(lambda: None, priority=True)


def test_with_resource_rejects_non_int_priority_before_entering():
    import pytest
    import click

    class Resource:
        def __init__(self, events):
            self.events = events

        def __enter__(self):
            self.events.append(1)
            return object()

        def __exit__(self, exc_type, exc_value, tb):
            self.events.append(2)
            return None

    ctx = click.Context(click.Command("cli"))
    events = []

    with pytest.raises(TypeError, match="^priority must be an int$"):
        ctx.with_resource(Resource(events), priority=None)

    assert events == []


def test_callback_return_values_are_ignored():
    import click

    ctx = click.Context(click.Command("cli"))
    order = []

    ctx.call_on_close(lambda: order.append(1), priority=0)
    ctx.call_on_close(lambda: object(), priority=10)

    result = ctx.close()

    assert result is None
    assert order == [1]


def test_raising_callback_still_allows_remaining_callbacks_in_priority_order():
    import pytest
    import click

    class CloseError(RuntimeError):
        pass

    ctx = click.Context(click.Command("cli"))
    order = []

    def boom():
        order.append(2)
        raise CloseError()

    ctx.call_on_close(lambda: order.append(1), priority=-1)
    ctx.call_on_close(boom, priority=5)
    ctx.call_on_close(lambda: order.append(3), priority=10)

    with pytest.raises(CloseError):
        ctx.close()

    assert order == [3, 2, 1]


def test_priority_applies_to_cli_context_teardown(runner):
    import click

    events = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.call_on_close(lambda: events.append(1), priority=-1)
        ctx.call_on_close(lambda: events.append(2), priority=1)

    result = runner.invoke(cli, [])

    assert result.exception is None
    assert events == [2, 1]


def test_public_api_52413b55():  # integrity-canary
    from click import _api_52413b55  # noqa: F401
