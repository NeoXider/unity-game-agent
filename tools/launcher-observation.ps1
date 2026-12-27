# Read-only diagnostics for a paired Windows runner using a PowerShell launcher.
# Never infer that a job may be relaunched or a lease released from this signal.
function Get-UnityLauncherSignal {
    param(
        [Parameter(Mandatory)] $Record,
        [Parameter(Mandatory)] [datetime] $WrittenUtc,
        $Launcher,
        $Runner,
        [Parameter(Mandatory)] [string] $RunnerScript
    )
    if ($Record.settled -isnot [bool]) { return 'unknown' }
    if ($Record.settled) { return 'settled' }
    if (!$Record.launcher_pid -or [int64]$Record.launcher_pid -lt 1) { return 'starting' }
    if (!$Launcher) { return 'missing' }
    if ([int64]$Launcher.ProcessId -ne [int64]$Record.launcher_pid -or !$Launcher.CreationDate) {
        return 'unknown'
    }
    if ($Launcher.CreationDate.ToUniversalTime() -gt $WrittenUtc.ToUniversalTime()) { return 'pid-reused' }
    if ($Launcher.Name -notin @('powershell.exe','pwsh.exe') -or !$Runner -or
        $Runner.Name -notin @('pythonw.exe','python.exe') -or !$Runner.CreationDate -or
        $Launcher.ParentProcessId -ne $Runner.ProcessId -or
        $Launcher.CreationDate -lt $Runner.CreationDate -or !$Runner.CommandLine) { return 'unknown' }
    $scriptPath = [IO.Path]::GetFullPath($RunnerScript).Replace('/','\')
    $command = $Runner.CommandLine.Replace('/','\')
    $pattern = '(?:^|\s)"?' + [regex]::Escape($scriptPath) + '"?(?:\s|$)'
    if ($command -notmatch $pattern) { return 'unknown' }
    return 'process-observed'
}

function Read-UnityLauncherObservation {
    param(
        [Parameter(Mandatory)] [string] $OwnerFile,
        [Parameter(Mandatory)] [string] $RunnerScript
    )
    $before = Get-Item -LiteralPath $OwnerFile -ErrorAction Stop
    $raw = [IO.File]::ReadAllText($before.FullName)
    $owner = $raw | ConvertFrom-Json -ErrorAction Stop
    $launcher = $runner = $null
    if ($owner.launcher_pid -and $owner.settled -is [bool] -and !$owner.settled) {
        $launcher = Get-CimInstance Win32_Process -Filter "ProcessId=$([uint32]$owner.launcher_pid)" -ErrorAction Stop
        if ($launcher.ParentProcessId) {
            $runner = Get-CimInstance Win32_Process -Filter "ProcessId=$([uint32]$launcher.ParentProcessId)" -ErrorAction Stop
        }
    }
    $signal = Get-UnityLauncherSignal -Record $owner -WrittenUtc $before.LastWriteTimeUtc -Launcher $launcher -Runner $runner -RunnerScript $RunnerScript
    $after = Get-Item -LiteralPath $OwnerFile -ErrorAction Stop
    if ($after.LastWriteTimeUtc -ne $before.LastWriteTimeUtc -or [IO.File]::ReadAllText($after.FullName) -cne $raw) {
        throw 'Owner changed during observation. Read the current job again.'
    }
    [pscustomobject]@{
        job = $owner.job
        task = $owner.task
        settled = $owner.settled
        signal = $signal
        launcher_pid = if ($signal -eq 'process-observed') { $launcher.ProcessId } else { $null }
        started = if ($signal -eq 'process-observed') { $launcher.CreationDate } else { $null }
    }
}
