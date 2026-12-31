' NFL Prime Time - Franchise office: starts the engine hidden, then opens its own window (Edge app mode)
Set sh = CreateObject("WScript.Shell"): Set fs = CreateObject("Scripting.FileSystemObject")
dir = fs.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
sh.Run "cmd /c (where pyw >nul 2>nul && pyw -3 prime_time_franchise_v4.py --no-browser) || pythonw prime_time_franchise_v4.py --no-browser", 0, False
WScript.Sleep 2500
sh.Run "msedge.exe --app=http://127.0.0.1:8728/ --window-size=1360,900", 1, False
