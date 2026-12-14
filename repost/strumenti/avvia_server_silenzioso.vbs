' Avvia il server locale della Dashboard (server_foto.py) in background senza finestra nera
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
cartellaStrumenti = fso.GetParentFolderName(WScript.ScriptFullName)
cartellaRepost = fso.GetParentFolderName(cartellaStrumenti)
fileLog = cartellaRepost & "\dati\server_foto.log"

comando = "cmd /c cd /d """ & cartellaRepost & """ && set PYTHONIOENCODING=utf-8 && (python ""strumenti\server_foto.py"" --no-browser > """ & fileLog & """ 2>&1 || py -3 ""strumenti\server_foto.py"" --no-browser > """ & fileLog & """ 2>&1)"
shell.Run comando, 0, False
