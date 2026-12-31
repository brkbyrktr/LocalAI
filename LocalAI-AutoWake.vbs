Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
portUp = False
On Error Resume Next
Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
http.setTimeouts 800, 800, 800, 800
http.Open "GET", "http://127.0.0.1:8787/api/state", False
http.Send
If Err.Number = 0 And http.Status = 200 Then portUp = True
On Error GoTo 0
If Not portUp Then
    baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
    shell.CurrentDirectory = baseDir
    cmd = """" & baseDir & "\.venv\Scripts\pythonw.exe"" """ & baseDir & "\supervisor.py"" --host 0.0.0.0 --port 8787 --no-browser --start-passive"
    shell.Run cmd, 0, False
End If
