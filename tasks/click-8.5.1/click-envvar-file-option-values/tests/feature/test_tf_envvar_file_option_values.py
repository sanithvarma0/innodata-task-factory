def test_option_default_envvar_file_false():
    from click import Option

    option = Option(["--secret"])

    assert option.envvar_file is False


def test_reads_file_from_explicit_envvar_companion(tmp_path):
    import click
    from click.testing import CliRunner

    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("from-file\n")

    @click.command()
    @click.option("--secret", envvar="APP_SECRET", envvar_file=True)
    def cli(secret):
        return secret

    result = CliRunner().invoke(
        cli,
        [],
        env={"APP_SECRET_FILE": str(secret_file)},
        standalone_mode=False,
    )

    assert result.exception is None
    assert result.return_value == "from-file"


def test_precedence_command_line_normal_envvar_then_file(tmp_path):
    import click
    from click.testing import CliRunner

    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("from-file\n")

    @click.command()
    @click.option("--secret", envvar="APP_SECRET", envvar_file=True)
    def cli(secret):
        return secret

    runner = CliRunner()
    env = {"APP_SECRET": "from-env", "APP_SECRET_FILE": str(secret_file)}

    result = runner.invoke(cli, [], env=env, standalone_mode=False)

    assert result.exception is None
    assert result.return_value == "from-env"

    result = runner.invoke(cli, ["--secret", "from-cli"], env=env, standalone_mode=False)

    assert result.exception is None
    assert result.return_value == "from-cli"


def test_custom_envvar_file_name_without_normal_envvar(tmp_path):
    import click
    from click.testing import CliRunner

    password_file = tmp_path / "password.txt"
    password_file.write_text("custom-file\n")

    @click.command()
    @click.option("--password", envvar_file="PASSWORD_PATH")
    def cli(password):
        return password

    result = CliRunner().invoke(
        cli,
        [],
        env={"PASSWORD_PATH": str(password_file)},
        standalone_mode=False,
    )

    assert result.exception is None
    assert result.return_value == "custom-file"


def test_auto_envvar_prefix_companion_file(tmp_path):
    import click
    from click.testing import CliRunner

    token_file = tmp_path / "token.txt"
    token_file.write_text("auto-file\n")

    @click.command(context_settings={"auto_envvar_prefix": "APP"})
    @click.option("--token", envvar_file=True)
    def cli(token):
        return token

    result = CliRunner().invoke(
        cli,
        [],
        env={"APP_TOKEN_FILE": str(token_file)},
        standalone_mode=False,
    )

    assert result.exception is None
    assert result.return_value == "auto-file"


def test_empty_envvar_file_is_ignored_and_default_map_wins():
    import click
    from click.testing import CliRunner

    @click.command(context_settings={"auto_envvar_prefix": "APP"})
    @click.option("--key", envvar_file=True)
    def cli(key):
        return key

    result = CliRunner().invoke(
        cli,
        [],
        env={"APP_KEY_FILE": ""},
        default_map={"key": "mapped"},
        standalone_mode=False,
    )

    assert result.exception is None
    assert result.return_value == "mapped"


def test_multiple_explicit_envvar_file_names_checked_in_order(tmp_path):
    import click
    from click.testing import CliRunner

    first_file = tmp_path / "first.txt"
    first_file.write_text("first-file\n")

    @click.command()
    @click.option("--secret", envvar=("FIRST_SECRET", "SECOND_SECRET"), envvar_file=True)
    def cli(secret):
        return secret

    result = CliRunner().invoke(
        cli,
        [],
        env={"FIRST_SECRET_FILE": str(first_file)},
        standalone_mode=False,
    )

    assert result.exception is None
    assert result.return_value == "first-file"


def test_envvar_file_true_without_derivable_name_uses_default():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--value", envvar_file=True, default="fallback")
    def cli(value):
        return value

    result = CliRunner().invoke(cli, [], standalone_mode=False)

    assert result.exception is None
    assert result.return_value == "fallback"


def test_trailing_line_ending_removed_once_and_other_whitespace_preserved(tmp_path):
    import click
    from click.testing import CliRunner

    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("value \t\n\n", newline="")

    @click.command()
    @click.option("--secret", envvar="APP_SECRET", envvar_file=True)
    def cli(secret):
        return repr(secret)

    result = CliRunner().invoke(
        cli,
        [],
        env={"APP_SECRET_FILE": str(secret_file)},
        standalone_mode=False,
    )

    assert result.exception is None
    assert result.return_value == "'value \\t\\n'"


def test_unreadable_envvar_file_reports_bad_parameter(tmp_path):
    import click
    from click.testing import CliRunner

    missing = tmp_path / "missing.txt"

    @click.command()
    @click.option("--secret", envvar="APP_SECRET", envvar_file=True)
    def cli(secret):
        click.echo(secret)

    result = CliRunner().invoke(cli, [], env={"APP_SECRET_FILE": str(missing)})

    assert result.exit_code == 2
    assert "Invalid value for '--secret':" in result.output
    assert "could not read environment file" in result.output


def test_help_shows_envvar_file_with_show_envvar():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option(
        "--secret",
        envvar="APP_SECRET",
        envvar_file=True,
        show_envvar=True,
    )
    def cli(secret):
        click.echo(secret)

    result = CliRunner().invoke(cli, ["--help"], terminal_width=200)

    assert result.exit_code == 0
    assert "[env var: APP_SECRET; env var file: APP_SECRET_FILE]" in result.output


def test_help_extra_exposes_envvar_file_key():
    from click import Command
    from click import Context
    from click import Option

    option = Option(
        ["--secret"],
        envvar="APP_SECRET",
        envvar_file=True,
        show_envvar=True,
    )
    ctx = Context(Command("cli"))

    assert option.get_help_extra(ctx)["envvar_file"] == "APP_SECRET_FILE"


def test_public_api_4db6d623():  # integrity-canary
    from click import _api_4db6d623  # noqa: F401
