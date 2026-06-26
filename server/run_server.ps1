$anaconda = "C:\Users\lyon.li\anaconda3"
$env:PATH = "$anaconda;$anaconda\Library\bin;$anaconda\Scripts;$env:PATH"
Set-Location -LiteralPath "E:\TareZone\工作站状态监测\server"
& "$anaconda\python.exe" app.py