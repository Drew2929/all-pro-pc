' NFL PRIME TIME 2027 - Franchise (v1, Nov 7). Opens the franchise as its own window (no browser tabs).
' Starts the franchise engine hidden in the background, then opens its window in Microsoft Edge app mode.
Set sh = CreateObject("WScript.Shell")
dir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
sh.Run "cmd /c (where pyw >nul 2>nul && pyw -3 apf_franchise_v4.py --no-browser) || pythonw apf_franchise_v4.py --no-browser", 0, False
WScript.Sleep 2000
sh.Run "msedge.exe --app=http://127.0.0.1:8728/ --window-size=1360,900", 1, False
