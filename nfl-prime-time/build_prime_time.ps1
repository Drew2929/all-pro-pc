# Builds NFL Prime Time in the folder that install.py has been run on.
#   powershell -ExecutionPolicy Bypass -File build_prime_time.ps1            the game and the launcher
#   ... -LauncherOnly    only the launcher          ... -Shaders    also compile the ray tracing shaders anew
param([switch]$LauncherOnly, [switch]$Shaders)
$root = $PSScriptRoot; $bin = Join-Path $root 'bin'; $src = Join-Path $root 'source\src'
if ($Shaders) {
  $dxc = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\dxc.exe" -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1
  if (-not $dxc) { throw 'dxc.exe was not found. It comes with the Windows SDK.' }
  foreach ($n in 'trace', 'time', 'soft', 'final') {
    & $dxc.FullName -nologo -T cs_6_5 -E "${n}_main" -O3 -Vn "g_$n" -Fh "$src\npt_rt_$n.h" "$src\npt_rt.hlsl"
    if ($LASTEXITCODE) { throw "The shader $n did not compile." }
  }
}
if (-not $LauncherOnly) {
  $game = Join-Path $bin 'NFL Prime Time Game.exe'; $built = Join-Path $bin '2K8 Legacy Edition.exe'   # the name the base build gives it
  if ((Test-Path $game) -and -not (Test-Path $built)) { Move-Item $game $built }   # so a second build knows it is not the first
  # The base mod's own build: checks your game files, finds the tools, recompiles the game on this PC.
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'source\build.ps1')
  $failed = $LASTEXITCODE
  if (Test-Path $built) { Move-Item -Force $built $game }
  if ($failed) { throw 'The game did not build. See build.log.' }
  # Standing grass is part of the mod: on unless it was already chosen. To turn it off: npt_grass = 0 in bin\video.toml.
  $video = Join-Path $bin 'video.toml'
  if (-not (Select-String -Path $video -Pattern '^npt_grass' -Quiet -ErrorAction SilentlyContinue)) { [IO.File]::AppendAllText($video, "`nnpt_grass = 1`n") }
}
$l = Join-Path $root 'launcher'; $f = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$csc = if (Test-Path $vswhere) { & $vswhere -latest -products * -find 'MSBuild\**\Bin\Roslyn\csc.exe' | Select-Object -First 1 }
if (-not $csc) { throw 'The C# compiler (csc.exe) of Visual Studio or its Build Tools was not found.' }
& $csc /nologo /target:winexe /platform:x64 /optimize+ /out:"$root\NFL Prime Time.exe" /win32icon:"$l\icon.ico" /resource:"$l\bg.jpg,bg.jpg" /resource:"$l\icon.ico,icon.ico" /r:"$f\WPF\PresentationCore.dll" /r:"$f\WPF\PresentationFramework.dll" /r:"$f\WPF\WindowsBase.dll" /r:"$f\System.Xaml.dll" /r:"$f\System.Core.dll" /r:"$f\System.dll" "$l\Launcher.cs"
if ($LASTEXITCODE) { throw 'The launcher did not build.' }
Write-Host 'Done. Start "NFL Prime Time.exe".' -ForegroundColor Green
