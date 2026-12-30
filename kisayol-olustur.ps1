# Masaüstüne "Video İndirici" kısayolu koyar. Sağ tık > PowerShell ile çalıştır.
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut(
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Video İndirici.lnk'))
$python = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $python)) { $python = (Get-Command pythonw.exe -ErrorAction Stop).Source }
$shortcut.TargetPath = $python
$shortcut.Arguments = '"' + (Join-Path $PSScriptRoot 'baslat.pyw') + '"'
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.IconLocation = "$env:SystemRoot\System32\imageres.dll,-184"
$shortcut.Save()
