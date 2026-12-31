@echo off
echo Copy the MAPI-Key in Civil NX: Apps, API Settings, Copy. It is stored for your Windows user only.
powershell -NoProfile -Command "$s=Read-Host 'Paste the key here (it stays hidden)' -AsSecureString; $k=(New-Object System.Net.NetworkCredential('',$s)).Password.Trim(); if($k){[Environment]::SetEnvironmentVariable('MIDAS_MAPI_KEY',$k,'User'); 'Key stored. Close and reopen Claude Code, Codex and this window.'}else{'Nothing was stored.'}"
pause
