import pytest


_ERROR = "suffixes must contain strings starting with '.'"


def test_path_suffix_string_sets_file_completion_metadata() -> None:
    from click import Path

    incomplete = "src/"
    path_type = Path(suffixes=".py")
    item = path_type.shell_complete(None, None, incomplete)[0]

    assert item.value == incomplete
    assert item.type == "file"
    assert item.suffixes == (".py",)


def test_file_suffix_sequence_preserves_order() -> None:
    from click import File

    suffixes = [".pyi", ".py", ".json"]
    file_type = File(suffixes=suffixes)
    item = file_type.shell_complete(None, None, "config")[0]

    assert item.value == "config"
    assert item.type == "file"
    assert item.suffixes == (".pyi", ".py", ".json")


@pytest.mark.parametrize(
    "suffixes",
    ["py", "", [".py", "txt"], [""], [1], 1, b".py"],
)
def test_invalid_suffixes_raise_exact_type_error(suffixes: object) -> None:
    from click import File
    from click import Path

    for cls in (Path, File):
        with pytest.raises(TypeError) as exc_info:
            cls(suffixes=suffixes)

        assert str(exc_info.value) == _ERROR


def test_suffixes_none_preserves_existing_completion_and_omits_info_dict_key() -> None:
    from click import File
    from click import Path

    path_type = Path(suffixes=None)
    path_item = path_type.shell_complete(None, None, "ab")[0]
    assert path_item.type == "file"
    assert path_item.suffixes is None
    assert "suffixes" not in path_type.to_info_dict()

    dir_type = Path(file_okay=False, suffixes=None)
    dir_item = dir_type.shell_complete(None, None, "ab")[0]
    assert dir_item.type == "dir"
    assert dir_item.suffixes is None
    assert "suffixes" not in dir_type.to_info_dict()

    file_type = File(suffixes=None)
    file_item = file_type.shell_complete(None, None, "ab")[0]
    assert file_item.type == "file"
    assert file_item.suffixes is None
    assert "suffixes" not in file_type.to_info_dict()


def test_configured_suffixes_are_reported_by_info_dict() -> None:
    from click import File
    from click import Path

    assert Path(suffixes=(".py", ".pyi")).to_info_dict()["suffixes"] == (
        ".py",
        ".pyi",
    )
    assert File(suffixes=".json").to_info_dict()["suffixes"] == (".json",)


def test_suffixes_do_not_restrict_path_or_file_conversion(tmp_path) -> None:
    from click import File
    from click import Path

    data = "content"
    path = tmp_path / "data.bin"
    path.write_text(data)

    assert Path(exists=True, suffixes=".txt").convert(str(path), None, None) == str(
        path
    )

    f = File("r", suffixes=".txt").convert(str(path), None, None)

    try:
        assert f.read() == data
    finally:
        f.close()


def test_path_suffixes_force_file_completion_type() -> None:
    from click import Path

    item = Path(file_okay=False, suffixes=".py").shell_complete(None, None, "ab")[0]

    assert item.type == "file"
    assert item.suffixes == (".py",)


def test_existing_shell_formatters_keep_normal_file_marker() -> None:
    from click import Path
    from click.shell_completion import BashComplete
    from click.shell_completion import FishComplete

    item = Path(suffixes=".py").shell_complete(None, None, "ab")[0]

    assert (
        BashComplete(None, {}, "cli", "_CLICK_COMPLETE").format_completion(item)
        == "file,ab"
    )
    assert (
        FishComplete(None, {}, "cli", "_CLICK_COMPLETE").format_completion(item)
        == "file,ab"
    )


def test_public_api_f34d2363():  # integrity-canary
    from click import _api_f34d2363  # noqa: F401
