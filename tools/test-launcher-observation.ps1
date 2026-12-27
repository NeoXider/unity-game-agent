$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/launcher-observation.ps1"
$written = [datetime]::UtcNow
$file = Join-Path $PSScriptRoot 'runner fixture/la.py'
$owner = @{settled=$false;launcher_pid=77}
$client = @{ProcessId=77;ParentProcessId=11;Name='powershell.exe';CreationDate=$written.AddSeconds(-1)}
$hostApp = @{ProcessId=11;Name='pythonw.exe';CreationDate=$written.AddSeconds(-50);CommandLine=('pythonw "' + $file + '" serve')}
function Assert-LauncherSignal {
    param([string] $Expected, $Rec, $Proc, $Parent)
    $result = Get-UnityLauncherSignal -Record $Rec -WrittenUtc $written -Launcher $Proc -Runner $Parent -RunnerScript $file
    if ($result -cne $Expected) { throw "Expected $Expected, got $result" }
}
Assert-LauncherSignal 'process-observed' $owner $client $hostApp
$new = $client.Clone()
$new.CreationDate = $written.AddHours(1)
Assert-LauncherSignal 'pid-reused' $owner $new $hostApp
Assert-LauncherSignal 'settled' @{settled=$true;launcher_pid=77} $new $hostApp
Assert-LauncherSignal 'missing' $owner $null $null
Assert-LauncherSignal 'starting' @{settled=$false;launcher_pid=$null} $null $null
$wrong = $hostApp.Clone()
$wrong.CommandLine = 'pythonw "' + $file + '.other"'
Assert-LauncherSignal 'unknown' $owner $client $wrong
$wrong = $hostApp.Clone()
$wrong.CreationDate = $written
Assert-LauncherSignal 'unknown' $owner $client $wrong
Assert-LauncherSignal 'unknown' @{launcher_pid=77} $client $hostApp
'8 launcher observation checks passed'
