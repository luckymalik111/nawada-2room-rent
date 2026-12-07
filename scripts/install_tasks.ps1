# RentBot - Windows Task Scheduler setup (dobara chalana safe hai; purane tasks overwrite hote hain)
# Chalao:  powershell -ExecutionPolicy Bypass -File scripts\install_tasks.ps1
param(
  [string]$Root = "D:\rent_pipeline",
  [string]$Py = "C:\Python314\pythonw.exe"
)
$ErrorActionPreference = "Stop"
$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

function New-Settings([int]$hours) {
  $limit = if ($hours -le 0) { [TimeSpan]::Zero } else { New-TimeSpan -Hours $hours }
  New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit $limit -MultipleInstances IgnoreNew -Priority 5
}

function Register-RentTask([string]$Name, [string]$CmdArgs, $Trigger, [int]$Hours = 1) {
  $action = New-ScheduledTaskAction -Execute $Py -Argument "`"$Root\run.py`" $CmdArgs" -WorkingDirectory $Root
  Register-ScheduledTask -TaskName "RentBot-$Name" -Action $action -Trigger $Trigger -Settings (New-Settings $Hours) `
    -Principal $principal -Description "RentBot (2 Room Set Nawada) - $CmdArgs" -Force | Out-Null
  Write-Output "OK  RentBot-$Name  ->  run.py $CmdArgs"
}

$cfg = Get-Content "$Root\config\settings.yaml" -Raw
$m = [regex]::Match($cfg, 'morning:\s*\{time:\s*"(\d\d:\d\d)"'); $morning = if ($m.Success) { $m.Groups[1].Value } else { "09:30" }
$e = [regex]::Match($cfg, 'evening:\s*\{time:\s*"(\d\d:\d\d)"'); $evening = if ($e.Success) { $e.Groups[1].Value } else { "19:30" }

Register-RentTask "Status-Morning" "wa-post --slot morning" (New-ScheduledTaskTrigger -Daily -At $morning)
Register-RentTask "Status-Evening" "wa-post --slot evening" (New-ScheduledTaskTrigger -Daily -At $evening)

$wd = New-ScheduledTaskTrigger -Once -At ((Get-Date).Date.AddMinutes(5)) -RepetitionInterval (New-TimeSpan -Minutes 30)
try { $wd.Repetition.Duration = "" } catch {}
Register-RentTask "Watchdog" "watchdog" $wd

Register-RentTask "Report" "report" (New-ScheduledTaskTrigger -Daily -At "21:00")
Register-RentTask "Backup" "backup" (New-ScheduledTaskTrigger -Daily -At "23:30") 2
Register-RentTask "Bot" "bot" (New-ScheduledTaskTrigger -AtLogOn -User $user) 0

Get-ScheduledTask -TaskName "RentBot-*" | Select-Object TaskName, State | Format-Table -AutoSize | Out-String
