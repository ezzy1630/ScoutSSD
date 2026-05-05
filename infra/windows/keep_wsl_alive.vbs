Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "wsl -d Ubuntu-24.04 -u root -e bash -c 'exec sleep infinity'", 0, False
