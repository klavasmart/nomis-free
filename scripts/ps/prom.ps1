<#!
.SYNOPSIS
    Prometheus helpers for Nomis from PowerShell.
.DESCRIPTION
    Validates Prometheus configuration/rules via `promtool` inside WSL and
    optionally triggers a hot reload before checking key Nomis metrics.
.PARAMETER Command
    "reload" performs promtool validation and hits the reload endpoint.
    "status" (default) queries `up{job="nomis"}` and `nomis_ready_degraded`.
.PARAMETER Distro
    Optional WSL distro name. Defaults to $Env:NOMIS_WSL_DISTRO or the default distro.
#>
[CmdletBinding()]
param(
    [Parameter(Position=0)]
    [ValidateSet('status','reload')]
    [string]$Command = 'status',

    [Parameter(Position=1)]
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

switch ($Command) {
    'reload' {
        Invoke-WSLCommand @('sudo','promtool','check','config','/etc/prometheus/prometheus.yml')
        Invoke-WSLCommand @('sudo','promtool','check','rules','/etc/prometheus/rules/nomis.recording.yml')
        Invoke-WSLCommand @('sudo','promtool','check','rules','/etc/prometheus/rules/nomis.latency.alerts.yml')
        Invoke-WSLCommand @('curl','-s','-X','POST','http://127.0.0.1:9090/-/reload') | Out-Null
        Write-Host "Prometheus configuration reloaded."
    }
    'status' {
        Invoke-WSLCommand @('curl','-gs','http://127.0.0.1:9090/api/v1/query?query=up{job="nomis"}')
        Invoke-WSLCommand @('curl','-gs','http://127.0.0.1:9090/api/v1/query?query=nomis_ready_degraded')
    }
}
