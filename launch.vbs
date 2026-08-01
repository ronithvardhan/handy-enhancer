' launch.vbs — Silent launcher for Handy Enhancer (no console window)
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\ronit\handy-enhancer"
WshShell.Run """C:\Users\ronit\handy-enhancer\venv\Scripts\pythonw.exe"" ""C:\Users\ronit\handy-enhancer\main.py""", 0, False
