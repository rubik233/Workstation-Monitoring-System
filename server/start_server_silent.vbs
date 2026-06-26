Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "powershell -ExecutionPolicy Bypass -WindowStyle Hidden -File ""E:\TareZone\工作站状态监测\server\run_server.ps1""", 0, False
