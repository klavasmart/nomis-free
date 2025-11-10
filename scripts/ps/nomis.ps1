<#!
.SYNOPSIS
    Manage Nomis systemd units from PowerShell via WSL.
.DESCRIPTION
    Wraps `wsl.exe` calls to start, stop, restart, or check the status of
    `nomis-web.service` and `nomis-faiss-worker.service` inside the WSL distro.
.PARAMETER Command
    One of start, stop, restart, status.
.PARAMETER Distro
    Optional WSL distro name. Defaults to $Env:NOMIS_WSL_DISTRO or the default distro.
.EXAMPLE
    .\nomis.ps1 start
    # Reloads units and ensures Nomis services are running.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true, Position=0)]
    [ValidateSet('start','stop','restart','status')]
    [string]$Command,

    [Parameter(Position=1)]
    [string]$Distro = $Env:NOMIS_WSL_DISTRO
)

$units = @('nomis-web.service','nomis-faiss-worker.service')

function Invoke-WSLCommand {
    param([string[]]$Arguments)
    $cmd = @('wsl.exe')
    if ($Distro) {
        $cmd += @('-d', $Distro)
    }
    $cmd += '--'
    $cmd += $Arguments
    & $cmd
}

switch ($Command) {
    'start' {
        Invoke-WSLCommand @('sudo','systemctl','daemon-reload') | Out-Null
        foreach ($unit in $units) {
            Invoke-WSLCommand @('sudo','systemctl','enable','--now',$unit) | Out-Null
        }
        $args = @('systemctl','is-active') + $units
        Invoke-WSLCommand $args
    }
    'stop' {
        foreach ($unit in $units) {
            Invoke-WSLCommand @('sudo','systemctl','stop',$unit) | Out-Null
        }
        $args = @('systemctl','status') + $units
        Invoke-WSLCommand $args
    }
    'restart' {
        foreach ($unit in $units) {
            Invoke-WSLCommand @('sudo','systemctl','restart',$unit) | Out-Null
        }
        $args = @('systemctl','status') + $units
        Invoke-WSLCommand $args
    }
    'status' {
        $args = @('systemctl','status') + $units
        Invoke-WSLCommand $args
    }
}
