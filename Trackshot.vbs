' Arranca Trackshot sin mostrar ninguna ventana de consola.
' Usar este archivo para el inicio automatico de Windows.
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = base
shell.Run """" & base & "\.venv\Scripts\pythonw.exe"" -m trackshot", 0, False
