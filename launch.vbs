' launch.vbs — Portable Silent Launcher for Ollama & Handy Enhancer v2.0
' Prevents duplicate "ollama app.exe" spawn-race against Windows Startup Ollama.lnk!
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
Set wmi = GetObject("winmgmts:\\.\root\cimv2")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
localAppData = WshShell.ExpandEnvironmentStrings("%LOCALAPPDATA%")

Function IsOllamaProcessPresent()
    Set procs = wmi.ExecQuery("SELECT Name FROM Win32_Process WHERE Name = 'ollama.exe' OR Name = 'ollama app.exe'")
    IsOllamaProcessPresent = (procs.Count > 0)
End Function

Function IsOllamaRunning()
    On Error Resume Next
    Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
    http.setTimeouts 1000, 1000, 1000, 1500
    http.open "GET", "http://127.0.0.1:11434/api/tags", False
    http.send
    If Err.Number = 0 Then
        If http.status = 200 Then
            IsOllamaRunning = True
            Exit Function
        End If
    End If
    IsOllamaRunning = False
    On Error GoTo 0
End Function

If Not IsOllamaRunning() Then
    If Not IsOllamaProcessPresent() Then
        ollamaApp = localAppData & "\Programs\Ollama\ollama app.exe"
        If fso.FileExists(ollamaApp) Then
            WshShell.Run """" & ollamaApp & """", 0, False
        Else
            WshShell.Run "ollama serve", 0, False
        End If
    End If

    For i = 1 To 15
        WScript.Sleep 1000
        If IsOllamaRunning() Then Exit For
    Next
End If

WshShell.CurrentDirectory = scriptDir
pythonwPath = scriptDir & "\venv\Scripts\pythonw.exe"
mainPyPath = scriptDir & "\main.py"

If fso.FileExists(pythonwPath) Then
    WshShell.Run """" & pythonwPath & """ """ & mainPyPath & """", 0, False
Else
    WshShell.Run "pythonw.exe """ & mainPyPath & """", 0, False
End If
