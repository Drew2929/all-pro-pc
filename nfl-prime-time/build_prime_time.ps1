# Builds NFL Prime Time in a Legacy Edition v0.8.0 folder that install.py has been run on.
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
  # Legacy Edition's own build: checks your game files, finds the tools, recompiles the game on this PC.
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'source\build.ps1')
  if ($LASTEXITCODE) { throw 'The game did not build. See build.log.' }
  Copy-Item -Force (Join-Path $bin '2K8 Legacy Edition.exe') (Join-Path $bin 'NFL Prime Time Game.exe')
}
$l = Join-Path $root 'launcher'; $f = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$csc = if (Test-Path $vswhere) { & $vswhere -latest -products * -find 'MSBuild\**\Bin\Roslyn\csc.exe' | Select-Object -First 1 }
if (-not $csc) { throw 'The C# compiler (csc.exe) of Visual Studio or its Build Tools was not found.' }
& $csc /nologo /target:winexe /platform:x64 /optimize+ /out:"$root\NFL Prime Time.exe" /win32icon:"$l\icon.ico" /resource:"$l\bg.jpg,bg.jpg" /resource:"$l\icon.ico,icon.ico" /r:"$f\WPF\PresentationCore.dll" /r:"$f\WPF\PresentationFramework.dll" /r:"$f\WPF\WindowsBase.dll" /r:"$f\System.Xaml.dll" /r:"$f\System.Core.dll" /r:"$f\System.dll" "$l\Launcher.cs"
if ($LASTEXITCODE) { throw 'The launcher did not build.' }
Write-Host 'Done. Start "NFL Prime Time.exe".' -ForegroundColor Green
