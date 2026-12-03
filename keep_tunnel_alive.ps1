# DARBI Permanent Tunnel Auto-Reconnect Script
$logFile = "d:\DARBI\web_preview\tunnel.log"
$urlFile = "d:\DARBI\web_preview\current_tunnel.txt"

while ($true) {
    Write-Output "Starting fresh tunnel connection at $(Get-Date)..." | Out-File -FilePath $logFile -Append
    if (Test-Path "d:\DARBI\web_preview\ssh_out.txt") { Remove-Item "d:\DARBI\web_preview\ssh_out.txt" -Force }
    $process = Start-Process -FilePath "ssh" -ArgumentList "-o StrictHostKeyChecking=no -o ServerAliveInterval=10 -o ServerAliveCountMax=2 -R 80:127.0.0.1:8085 serveo.net" -NoNewWindow -PassThru -RedirectStandardOutput "d:\DARBI\web_preview\ssh_out.txt" -RedirectStandardError "d:\DARBI\web_preview\ssh_err.txt"
    
    $activeUrl = ""
    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 1
        if (Test-Path "d:\DARBI\web_preview\ssh_out.txt") {
            $text = Get-Content "d:\DARBI\web_preview\ssh_out.txt" -Raw -ErrorAction SilentlyContinue
            if ($text -match 'https://[a-zA-Z0-9\-\.]+\.serveousercontent\.com') {
                $activeUrl = $matches[0]
                $activeUrl | Out-File -FilePath $urlFile -Force
                Write-Output "Active URL: $activeUrl" | Out-File -FilePath $logFile -Append
                break
            }
        }
    }

    # Monitor loop: check every 5 seconds if expired or dead
    while (-not $process.HasExited) {
        Start-Sleep -Seconds 5
        if (Test-Path "d:\DARBI\web_preview\ssh_out.txt") {
            $text = Get-Content "d:\DARBI\web_preview\ssh_out.txt" -Raw -ErrorAction SilentlyContinue
            if ($text -match 'expired' -or $text -match 'closed') {
                Write-Output "Detected expired tunnel at $(Get-Date), terminating..." | Out-File -FilePath $logFile -Append
                Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
                break
            }
        }
    }

    Write-Output "Tunnel exited, reconnecting..." | Out-File -FilePath $logFile -Append
    Start-Sleep -Seconds 1
}
