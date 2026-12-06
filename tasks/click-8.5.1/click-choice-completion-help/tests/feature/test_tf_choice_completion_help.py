def test_mapping_help_is_attached_to_completed_choices():
    from click import Choice

    choice = Choice(["start", "stop"], help={"start": "Start the service"})

    items = choice.shell_complete(None, None, "st")

    assert [(item.value, item.help) for item in items] == [
        ("start", "Start the service"),
        ("stop", None),
    ]


def test_callable_help_is_called_for_each_completed_choice_only():
    from click import Choice

    seen = []

    def describe(choice):
        seen.append(choice)
        return f"Help for {choice}"

    choice = Choice(["alpha", "beta"], help=describe)

    items = choice.shell_complete(None, None, "b")

    assert seen == ["beta"]
    assert [(item.value, item.help) for item in items] == [("beta", "Help for beta")]


def test_mapping_help_uses_original_choice_object_not_normalized_value():
    import enum

    from click import Choice

    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    choice = Choice(
        [Color.RED, Color.BLUE],
        case_sensitive=False,
        help={Color.RED: "Primary red"},
    )

    items = choice.shell_complete(None, None, "R")

    assert [(item.value, item.help) for item in items] == [("red", "Primary red")]


def test_callable_help_receives_original_choice_object():
    import enum

    from click import Choice

    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    seen = []

    def describe(choice):
        seen.append(choice)
        return "Primary blue"

    choice = Choice([Color.RED, Color.BLUE], help=describe)

    items = choice.shell_complete(None, None, "BLUE")

    assert seen == [Color.BLUE]
    assert [(item.value, item.help) for item in items] == [("BLUE", "Primary blue")]


def test_callable_help_exception_propagates_unchanged():
    import pytest

    from click import Choice

    error = RuntimeError()

    def describe(choice):
        raise error

    choice = Choice(["alpha"], help=describe)

    with pytest.raises(RuntimeError) as exc_info:
        choice.shell_complete(None, None, "")

    assert exc_info.value is error


def test_to_info_dict_includes_stringified_mapping_help_for_configured_choices_only():
    from click import Choice

    choice = Choice([1, 2, 3], help={1: "one", 3: "three", 4: "four"})

    assert choice.to_info_dict()["choice_help"] == {"1": "one", "3": "three"}


def test_to_info_dict_mapping_omits_missing_and_none_help_entries():
    from click import Choice

    choice = Choice(["a", "b", "c"], help={"a": "letter a", "b": None})

    assert choice.to_info_dict()["choice_help"] == {"a": "letter a"}


def test_to_info_dict_choice_help_is_none_for_callable_help():
    from click import Choice

    choice = Choice(["alpha"], help=lambda choice: "Alpha")

    assert choice.to_info_dict()["choice_help"] is None


def test_public_api_193af899():  # integrity-canary
    from click import _api_193af899  # noqa: F401
