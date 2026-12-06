import pytest


def test_duration_public_api_and_metadata():
    from click import DURATION, Duration

    assert isinstance(DURATION, Duration)
    assert DURATION.name == "duration"
    assert DURATION.get_metavar(None, None) == "DURATION"


def test_duration_returns_timedelta_unchanged():
    from datetime import timedelta

    from click import Duration

    value = timedelta(days=1, seconds=2)

    assert Duration().convert(value, None, None) is value


def test_duration_accepts_numeric_seconds():
    from datetime import timedelta

    from click import Duration

    duration = Duration()

    assert duration.convert(30, None, None) == timedelta(seconds=30)
    assert duration.convert(2.5, None, None) == timedelta(seconds=2.5)


def test_duration_parses_equivalent_part_forms():
    from datetime import timedelta

    from click import Duration

    duration = Duration()
    expected = timedelta(hours=1, minutes=30)

    assert duration.convert("1h 30m", None, None) == expected
    assert duration.convert("30m1h", None, None) == expected
    assert duration.convert("90m", None, None) == expected


def test_duration_parses_all_units_decimals_and_duplicate_units():
    from datetime import timedelta

    from click import Duration

    duration = Duration()

    assert duration.convert("2d 3h 4m 5s 6ms 7us", None, None) == timedelta(
        days=2, hours=3, minutes=4, seconds=5, milliseconds=6, microseconds=7
    )
    assert duration.convert(".5s 1.5s 500ms", None, None) == timedelta(seconds=2.5)


def test_duration_cli_option_and_help_use_duration_metavar():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--timeout", type=click.DURATION, required=True)
    def cli(timeout):
        click.echo(int(timeout.total_seconds()))

    runner = CliRunner()

    help_result = runner.invoke(cli, ["--help"], terminal_width=80)
    assert help_result.exit_code == 0
    assert "--timeout DURATION" in help_result.output

    result = runner.invoke(cli, ["--timeout", "1m30s"])
    assert result.exit_code == 0
    assert int(result.output.strip()) == 90


def test_duration_rejects_negative_by_default():
    from click import BadParameter, Duration

    with pytest.raises(BadParameter) as exc_info:
        Duration().convert("-1s", None, None)

    assert exc_info.value.message == "'-1s' is not a valid duration: negative durations are not allowed."
    assert "negative durations are not allowed" in exc_info.value.message


@pytest.mark.parametrize("value", ["", "1x", "h", "1s junk", "1 h"])
def test_duration_rejects_invalid_strings(value):
    from click import BadParameter, Duration

    with pytest.raises(BadParameter) as exc_info:
        Duration().convert(value, None, None)

    assert "is not a valid duration. Use numbers with units: d, h, m, s, ms, us." in exc_info.value.message


def test_duration_allows_negative_when_configured():
    from datetime import timedelta

    from click import Duration

    duration = Duration(allow_negative=True)

    assert duration.convert("-1m30s", None, None) == -timedelta(minutes=1, seconds=30)
    assert duration.convert(-1.5, None, None) == -timedelta(seconds=1.5)


def test_public_api_5d789f41():  # integrity-canary
    from click import _api_5d789f41  # noqa: F401
