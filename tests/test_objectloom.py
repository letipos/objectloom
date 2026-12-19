import objectloom


def test_import():
    assert objectloom.__name__ == "objectloom"


def test_console_entry_point_is_the_functional_cli():
    # The former "Hello" placeholder was deliberately replaced: ``main`` now
    # delegates to ``objectloom.cli.main`` and returns an exit status.
    import pytest

    with pytest.raises(SystemExit) as info:
        objectloom.main([])  # a subcommand is required -> argparse usage error
    assert info.value.code == 2
