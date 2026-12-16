# Windows PowerShell 5.1. GamePath is the installation folder containing Mordhau\Content.
param([string]$GamePath, [switch]$Remove)
$ErrorActionPreference = 'Stop'

function Get-PakHash([string]$Path) {
    # Windows PowerShell may run without the Get-FileHash cmdlet.
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = $sha.ComputeHash([IO.File]::ReadAllBytes($Path))
        return [BitConverter]::ToString($bytes).Replace('-', '')
    } finally { $sha.Dispose() }
}

function Find-Mordhau {
    $steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if ($steam) {
        $libraries = @($steam)
        $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $vdf) {
            foreach ($line in [IO.File]::ReadAllLines($vdf)) {
                if ($line -match '^\s*"path"\s+"([^"]+)"') {
                    $libraries += $Matches[1].Replace('\\', '\')
                }
            }
        }
        foreach ($library in $libraries) {
            $root = Join-Path $library 'steamapps\common\Mordhau'
            if (Test-Path -LiteralPath "$root\Mordhau\Content") { return $root }
        }
    }

    $manifests = Join-Path $env:ProgramData 'Epic\EpicGamesLauncher\Data\Manifests'
    foreach ($file in Get-ChildItem -LiteralPath $manifests -Filter '*.item' -ErrorAction SilentlyContinue) {
        try { $item = [IO.File]::ReadAllText($file.FullName) | ConvertFrom-Json }
        catch { continue }
        if ($item.InstallLocation -and (Test-Path -LiteralPath "$($item.InstallLocation)\Mordhau\Content")) {
            return $item.InstallLocation
        }
    }
    return (Read-Host 'Enter the Mordhau install folder containing Mordhau\Content').Trim('"')
}

if (Get-Process -Name 'Mordhau', 'Mordhau-Win64-Shipping' -ErrorAction SilentlyContinue) {
    throw 'Close Mordhau and try again.'
}
if (!$GamePath) { $GamePath = Find-Mordhau }
$paks = Join-Path $GamePath 'Mordhau\Content\CustomPaks'
$ini = Join-Path $env:LOCALAPPDATA 'Mordhau\Saved\Config\WindowsClient\Game.ini'
$dist = Join-Path $PSScriptRoot 'dist'
if (!(Test-Path -LiteralPath $dist) -and (Split-Path (Split-Path $PSScriptRoot) -Leaf) -eq 'installers') {
    $dist = Join-Path $PSScriptRoot '..\..\dist'
}
$manifest = [IO.File]::ReadAllText((Join-Path $dist 'manifest.json')) | ConvertFrom-Json
$source = Join-Path $dist 'MirrorMod.pak'
$target = Join-Path $paks 'MirrorMod.pak'
$receipt = "$target.sha256"
$header = '[/AutoLoader/BP_AutoLoaderActor.BP_AutoLoaderActor_C]'
$startup = 'ModStartupMap=/AutoLoader/ClientModNew_MainMenu.ClientModNew_MainMenu'
$entry = $manifest.client_line
if (!$entry) { throw 'Missing AutoLoader entry in manifest.json.' }

if (!(Test-Path -LiteralPath $paks -PathType Container)) { throw "CustomPaks not found at $paks" }
if (!$Remove -and !(Test-Path -LiteralPath (Join-Path $paks 'AutoLoaderWindowsClient.pak'))) {
    throw 'Install the ClientSide Mod AutoLoader first.'
}
$hash = Get-PakHash $source
if (Test-Path -LiteralPath $target) {
    $existing = Get-PakHash $target
    if ($existing -ne $hash -and (!(Test-Path -LiteralPath $receipt) -or
            [IO.File]::ReadAllText($receipt).Trim() -ne $existing)) {
        throw "Unrecognized package at $target. Move it aside first."
    }
}

# Keep the original encoding, line endings and unrelated settings.
$reader = [IO.StreamReader]::new($ini, [Text.UTF8Encoding]::new($false, $true))
try {
    $original = $reader.ReadToEnd()
    $encoding = $reader.CurrentEncoding
} finally { $reader.Dispose() }
$pattern = '(?m)^[ \t]*' + [regex]::Escape($entry) + '[ \t]*(?:\r?\n|\z)'
$updated = [regex]::Replace($original, $pattern, '')
if (!$Remove) {
    $section = [regex]::Matches($updated, '(?m)^[ \t]*' + [regex]::Escape($header) + '[ \t]*\r?$')
    if ($section.Count -ne 1 -or ($updated -split '\r?\n') -notcontains $startup) {
        throw 'Expected an existing AutoLoader setup in Game.ini.'
    }
    $newline = if ($original.Contains("`r`n")) { "`r`n" } else { "`n" }
    $index = $section[0].Index + $section[0].Value.TrimEnd("`r").Length
    $updated = $updated.Insert($index, $newline + $entry)
    if (!(Test-Path -LiteralPath "$ini.before-MirrorMod")) {
        [IO.File]::Copy($ini, "$ini.before-MirrorMod")
    }
    [IO.File]::Copy($source, $target, $true)
    [IO.File]::WriteAllText($receipt, $hash)
}
if ($updated -cne $original) {
    $temp = "$ini.$PID.tmp"
    try {
        [IO.File]::WriteAllText($temp, $updated, $encoding)
        [IO.File]::Replace($temp, $ini, [NullString]::Value)
    } finally {
        if (Test-Path -LiteralPath $temp) { [IO.File]::Delete($temp) }
    }
}
if ($Remove) {
    [IO.File]::Delete($target)
    [IO.File]::Delete($receipt)
    Write-Host 'MirrorMod removed.'
} else {
    Write-Host "MirrorMod $($manifest.version) installed in $paks."
}
