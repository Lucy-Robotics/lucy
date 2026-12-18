param(
    [Parameter(Mandatory)][string]$Channel,
    [string]$Build = "",
    [string]$Output = "releases"
)
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "../..")
$app = Join-Path $root "apps/windows"

$version = (Get-Content (Join-Path $root "version.txt") -Raw).Trim().TrimStart('v')
if ($Build) { $version = if ($version.Contains('-')) { "$version.$Build" } else { "$version-dev.$Build" } }
Write-Host "Packing Lucy $version for the $Channel channel"

dotnet publish (Join-Path $app "Lucy_windows.csproj") --configuration Release --runtime win-x64 --self-contained true `
    -p:PublishSingleFile=false -p:Version=$version --output (Join-Path $app "publish")
if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed" }

$tools = Join-Path $app ".vpk"
if (-not (Test-Path (Join-Path $tools "vpk.exe"))) {
    dotnet tool install vpk --version 1.2.161 --tool-path $tools
    if ($LASTEXITCODE -ne 0) { throw "could not install vpk" }
}
if ($env:GITHUB_PATH) { Add-Content -Path $env:GITHUB_PATH -Value $tools }

& (Join-Path $tools "vpk.exe") pack --packId LucyRobotics.Lucy --packTitle Lucy --packAuthors "Lucy Robotics" --packVersion $version `
    --packDir (Join-Path $app "publish") --mainExe Lucy.exe --icon (Join-Path $app "assets/logo.ico") `
    --channel $Channel --delta None --shortcuts StartMenuRoot --noPortable --outputDir $Output
if ($LASTEXITCODE -ne 0) { throw "vpk pack failed" }

$got = (Get-Item (Join-Path $app "publish/Lucy.exe")).VersionInfo.ProductVersion
if (-not $got.StartsWith($version)) { throw "Lucy.exe version $got does not match $version" }
