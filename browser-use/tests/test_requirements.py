def test_bs4_importable():
    import importlib

    spec = importlib.util.find_spec("bs4")
    assert spec is not None, "beautifulsoup4 (bs4) is not installed"
