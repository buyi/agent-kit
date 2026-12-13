<#
.SYNOPSIS
  Link shared agent-kit skills into Windows Agent host directories using NTFS Junctions
  (no Administrator privilege required).
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SkillsSrc = Join-Path $RepoRoot "skills"
$HomeDir = $env:USERPROFILE

$HostDirs = @(
  (Join-Path $HomeDir ".agents\skills"),
  (Join-Path $HomeDir ".claude\skills"),
  (Join-Path $HomeDir ".codex\skills")
)

$CoreGeminiSkills = @(
  "design-hardening-gate",
  "dual-native-fsd-app-blueprint",
  "self-loop-dev",
  "loopit-auto-loop",
  "loopit-iap-order-query",
  "loopit-release-metrics-poll",
  "loopit-webview-device-ops",
  "loopit-webview-perf-loop",
  "android-apk-debug-mitm-repack",
  "android-8083-panel-observability",
  "re-workbench",
  "socratic-tutor"
)

function Set-DirJunction {
  param([string]$Target, [string]$LinkPath)
  if (Test-Path $LinkPath) {
    $item = Get-Item $LinkPath -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
      cmd /c rmdir "$LinkPath" | Out-Null
    } else {
      return "skipped"
    }
  }
  New-Item -ItemType Junction -Path $LinkPath -Target $Target | Out-Null
  return "linked"
}

$linked = 0
$skipped = 0

foreach ($hostDir in $HostDirs) {
  New-Item -ItemType Directory -Force -Path $hostDir | Out-Null
  foreach ($skillDir in Get-ChildItem -Path $SkillsSrc -Directory) {
    $res = Set-DirJunction -Target $skillDir.FullName -LinkPath (Join-Path $hostDir $skillDir.Name)
    if ($res -eq "linked") { $linked++ } else { $skipped++ }
  }
}

$GeminiDir = Join-Path $HomeDir ".gemini\config\skills"
New-Item -ItemType Directory -Force -Path $GeminiDir | Out-Null
foreach ($skillName in $CoreGeminiSkills) {
  $src = Join-Path $SkillsSrc $skillName
  if (Test-Path $src) {
    $null = Set-DirJunction -Target $src -LinkPath (Join-Path $GeminiDir $skillName)
  }
}

Write-Host "[install.ps1] done: linked=$linked, skipped_non_junction=$skipped"
Write-Host "[install.ps1] skills=$SkillsSrc"
