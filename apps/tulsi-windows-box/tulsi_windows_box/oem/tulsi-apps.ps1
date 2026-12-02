# Windows Box (TulsiOS, ADR 0060): lists the programs in the Start menu, with
# their icons, for TulsiOS's menu. Run by `tulsi-windows-box --refresh-apps` as a
# hidden RemoteApp; writes apps.json and PNG icons to -Out (a folder in the
# person's TulsiOS home, shared for the session as \\tsclient\home).
param([Parameter(Mandatory = $true)][string]$Out)

$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Drawing
New-Item -ItemType Directory -Force -Path (Join-Path $Out 'icons') | Out-Null

$shell = New-Object -ComObject WScript.Shell
$roots = @(
  [Environment]::GetFolderPath('CommonStartMenu'),
  [Environment]::GetFolderPath('StartMenu')
)
$skip = 'uninstall|readme|read me|help|documentation|website|release notes|license|licence|changelog'

$seen = @{}
$apps = @()
foreach ($root in $roots) {
  Get-ChildItem -Path $root -Recurse -Filter *.lnk | ForEach-Object {
    $name = $_.BaseName
    if ($name -match $skip) { return }
    $link = $shell.CreateShortcut($_.FullName)
    $target = $link.TargetPath
    if (-not $target -or -not $target.ToLower().EndsWith('.exe')) { return }
    if (-not (Test-Path $target)) { return }
    $key = $target.ToLower() + '|' + $link.Arguments
    if ($seen.ContainsKey($key)) { return }
    $seen[$key] = $true
    $id = ($name.ToLower() -replace '[^a-z0-9]+', '-').Trim('-')
    if (-not $id) { return }
    $icon = ''
    try {
      $ico = [System.Drawing.Icon]::ExtractAssociatedIcon($target)
      if ($ico) {
        $png = Join-Path (Join-Path $Out 'icons') ($id + '.png')
        $ico.ToBitmap().Save($png, [System.Drawing.Imaging.ImageFormat]::Png)
        $icon = 'icons/' + $id + '.png'
      }
    } catch {}
    $apps += [ordered]@{
      id = $id; name = $name; program = $target; args = $link.Arguments; icon = $icon
    }
  }
}

$json = [ordered]@{ apps = $apps } | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText((Join-Path $Out 'apps.json'), $json, (New-Object Text.UTF8Encoding $false))
