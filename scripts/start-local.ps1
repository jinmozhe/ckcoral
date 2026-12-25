[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("all", "backend", "admin", "web")]
    [string]$Target = "all",

    [switch]$Migrate,
    [switch]$SkipMigrate,
    [switch]$CheckPermissions,
    [switch]$SkipCheckPermissions,
    [switch]$ApplyPermissions,
    [switch]$SkipRedis,
    [switch]$SkipPgCheck,
    [switch]$StopRedis
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

# 本地一键及分端统一启动入口，转调 Node 脚本避免编码差异，详见 scripts/start-local.mjs。
$entryScript = Join-Path $PSScriptRoot "start-local.mjs"
$nodeArguments = [System.Collections.Generic.List[string]]::new()
$nodeArguments.Add($entryScript)
$nodeArguments.Add($Target)

if ($Migrate) { $nodeArguments.Add("--migrate") }
if ($SkipMigrate) { $nodeArguments.Add("--skip-migrate") }
if ($CheckPermissions) { $nodeArguments.Add("--check-permissions") }
if ($SkipCheckPermissions) { $nodeArguments.Add("--skip-check-permissions") }
if ($ApplyPermissions) { $nodeArguments.Add("--apply-permissions") }
if ($SkipRedis) { $nodeArguments.Add("--skip-redis") }
if ($SkipPgCheck) { $nodeArguments.Add("--skip-pg-check") }
if ($StopRedis) { $nodeArguments.Add("--stop-redis") }

& node @nodeArguments
exit $LASTEXITCODE
