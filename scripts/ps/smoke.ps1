<#!
.SYNOPSIS
    Run Nomis smoke checks (HTTP/SSE + Prometheus) from PowerShell.
.PARAMETER Distro
    Optional WSL distro name. Defaults to $Env:NOMIS_WSL_DISTRO or the default distro.
#>
[CmdletBinding()]
param(
    [Parameter(Position=0)]
    [string]$Distro = $Env:NOMIS_WSL_DISTRO
)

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

Invoke-WSLCommand @('nomis-smoke-all')
Invoke-WSLCommand @('nomis-prom-smoke')
