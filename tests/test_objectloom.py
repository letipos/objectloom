import objectloom


def test_import():
    assert objectloom.__name__ == "objectloom"


def test_main(capsys):
    objectloom.main()
    captured = capsys.readouterr()
    assert "Hello from objectloom!" in captured.out
