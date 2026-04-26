def test_chrome_profile_root_windows():
    from platform_host import chrome_profile_root
    import os

    os.environ.setdefault("LOCALAPPDATA", r"C:\Users\test\AppData\Local")
    path = chrome_profile_root("win32")
    assert "Google" in str(path) and "Chrome" in str(path)


def test_chrome_profile_root_linux():
    from platform_host import chrome_profile_root

    path = chrome_profile_root("linux")
    assert str(path).endswith("google-chrome") or "/mnt/c/Users/" in str(path)


def test_is_wsl_function_exists():
    from platform_host import _is_wsl

    result = _is_wsl()
    assert isinstance(result, bool)


def test_wsl_windows_username_function_exists():
    from platform_host import _wsl_windows_username

    result = _wsl_windows_username()
    assert isinstance(result, str)
