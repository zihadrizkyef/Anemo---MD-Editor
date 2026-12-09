<#
.SYNOPSIS
Measure Anemo startup: window shown, text editor ready, rich preview ready.

.DESCRIPTION
Runs Anemo.exe several times with a small sample Markdown file and reports
median / min / max for three points, in milliseconds:

  window  The process has a native main window (MainWindowHandle != 0).
  editor  The first document is loaded and the text editor can be typed in.
  rich    The Milkdown rich preview is mounted and showing the document.

The editor and rich points come from the app itself. Only when the
ANEMO_BENCH_FILE environment variable is set does app.py inject the bench flag
into index.html and accept POST /api/bench-mark; the frontend then appends
"editor <epoch-ms>" / "rich <epoch-ms>" to that file. A normal launch does
none of this. Absolute epoch milliseconds make the marks comparable with this
script's own pre-launch start time.

.PARAMETER Exe
Path to Anemo.exe (for example dist\Anemo\Anemo.exe).

.PARAMETER Runs
Number of measured starts. Median is reported over these runs. Default 5.

.PARAMETER TimeoutSec
Per-run timeout for the window and for the frontend marks. Default 30.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bench_startup.ps1 -Exe dist\Anemo\Anemo.exe
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Exe,
    [int]$Runs = 5,
    [int]$TimeoutSec = 30
)

$ErrorActionPreference = "Stop"

function Get-EpochMs {
    return [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
}

function Stop-Anemo {
    foreach ($p in @(Get-Process -Name "Anemo" -ErrorAction SilentlyContinue)) {
        try { $p.Kill() } catch { }
        try { [void]$p.WaitForExit(5000) } catch { }
    }
    $deadline = [DateTime]::UtcNow.AddSeconds(10)
    while ([DateTime]::UtcNow -lt $deadline) {
        $remaining = @(Get-Process -Name "Anemo" -ErrorAction SilentlyContinue)
        if ($remaining.Count -eq 0) { return }
        Start-Sleep -Milliseconds 100
    }
    throw "Anemo.exe is still running; close it manually and retry."
}

function Read-BenchMarks {
    param([string]$Path)
    $marks = @{}
    if (-not (Test-Path -LiteralPath $Path)) { return $marks }
    try {
        foreach ($line in @(Get-Content -LiteralPath $Path -ErrorAction Stop)) {
            if ($line -match '^\s*(editor|rich)\s+(\d+)\s*$') {
                $marks[$Matches[1]] = [double]$Matches[2]
            }
        }
    } catch {
        # The app may be appending at this instant; the next poll retries.
    }
    return $marks
}

function Get-Stats {
    param([double[]]$Values)
    $sorted = @($Values | Sort-Object)
    $n = $sorted.Count
    if ($n -eq 0) { throw "No samples." }
    if (($n % 2) -eq 1) {
        $median = [double]$sorted[[int][math]::Floor($n / 2.0)]
    } else {
        $median = ([double]$sorted[[int]($n / 2 - 1)] + [double]$sorted[[int]($n / 2)]) / 2.0
    }
    return [pscustomobject]@{
        Median = $median
        Min    = [double]$sorted[0]
        Max    = [double]$sorted[$n - 1]
    }
}

if ($Runs -lt 1) { throw "-Runs must be at least 1." }
$exePath = (Resolve-Path -LiteralPath $Exe).Path
if (-not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
    throw "Exe not found: $Exe"
}

$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("anemo-bench-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tempRoot | Out-Null
$samplePath = Join-Path $tempRoot "sample.md"
$sample = @(
    "# Contoh benchmark",
    "",
    "Dokumen kecil untuk mengukur startup Anemo.",
    "",
    "- satu",
    "- dua",
    "",
    "Paragraf biasa dengan **teks tebal** dan *miring*."
) -join "`n"
[System.IO.File]::WriteAllText($samplePath, $sample, [System.Text.UTF8Encoding]::new($false))

$results = @{
    window = New-Object System.Collections.Generic.List[double]
    editor = New-Object System.Collections.Generic.List[double]
    rich   = New-Object System.Collections.Generic.List[double]
}
$rows = New-Object System.Collections.Generic.List[object]
$previousBench = $env:ANEMO_BENCH_FILE

try {
    Write-Host ""
    Write-Host "Anemo startup benchmark"
    Write-Host ("Exe   : " + $exePath)
    Write-Host ("Runs  : " + $Runs)
    Write-Host ""

    for ($run = 1; $run -le $Runs; $run++) {
        Stop-Anemo
        Start-Sleep -Milliseconds 400

        $benchFile = Join-Path $tempRoot ("bench-" + $run + ".txt")
        Remove-Item -LiteralPath $benchFile -ErrorAction SilentlyContinue
        $env:ANEMO_BENCH_FILE = $benchFile

        $startMs = Get-EpochMs
        $watch = [System.Diagnostics.Stopwatch]::StartNew()
        $argument = '"' + $samplePath + '"'
        $proc = Start-Process -FilePath $exePath -ArgumentList $argument -PassThru

        $windowDeadline = [DateTime]::UtcNow.AddSeconds($TimeoutSec)
        $windowMs = $null
        while ([DateTime]::UtcNow -lt $windowDeadline) {
            if ($proc.HasExited) {
                throw "Anemo.exe exited before its window appeared (run $run)."
            }
            $proc.Refresh()
            if ($proc.MainWindowHandle -ne [IntPtr]::Zero) {
                $windowMs = $watch.Elapsed.TotalMilliseconds
                break
            }
            Start-Sleep -Milliseconds 10
        }
        if ($null -eq $windowMs) {
            throw "No main window within $TimeoutSec s (run $run)."
        }

        $markDeadline = [DateTime]::UtcNow.AddSeconds($TimeoutSec)
        $editorMs = $null
        $richMs = $null
        while ([DateTime]::UtcNow -lt $markDeadline) {
            $marks = Read-BenchMarks -Path $benchFile
            if ($null -eq $editorMs -and $marks.ContainsKey("editor")) {
                $editorMs = $marks["editor"] - $startMs
            }
            if ($null -eq $richMs -and $marks.ContainsKey("rich")) {
                $richMs = $marks["rich"] - $startMs
            }
            if ($null -ne $editorMs -and $null -ne $richMs) { break }
            if ($proc.HasExited) { break }
            Start-Sleep -Milliseconds 10
        }

        if ($null -eq $editorMs) {
            $seen = @((Read-BenchMarks -Path $benchFile).Keys) -join ", "
            throw "No 'editor' mark within $TimeoutSec s (run $run; marks seen: '$seen')."
        }
        if ($null -eq $richMs) {
            $seen = @((Read-BenchMarks -Path $benchFile).Keys) -join ", "
            throw "No 'rich' mark within $TimeoutSec s (run $run; marks seen: '$seen')."
        }

        if ($editorMs -lt $windowMs) {
            Write-Warning ("Run {0}: editor ({1} ms) is earlier than window ({2} ms)." -f $run, [int]$editorMs, [int]$windowMs)
        }
        if ($richMs -lt $editorMs) {
            Write-Warning ("Run {0}: rich ({1} ms) is earlier than editor ({2} ms)." -f $run, [int]$richMs, [int]$editorMs)
        }

        $results.window.Add($windowMs)
        $results.editor.Add($editorMs)
        $results.rich.Add($richMs)
        $rows.Add([pscustomobject]@{
            Run       = $run
            Window_ms = [int][math]::Round($windowMs)
            Editor_ms = [int][math]::Round($editorMs)
            Rich_ms   = [int][math]::Round($richMs)
        })
        Write-Host ("Run {0}/{1}: window {2} ms, editor {3} ms, rich {4} ms" -f `
            $run, $Runs, [int][math]::Round($windowMs), [int][math]::Round($editorMs), [int][math]::Round($richMs))
    }

    Write-Host ""
    $rows | Format-Table -AutoSize | Out-String | Write-Host

    $summary = foreach ($name in @("window", "editor", "rich")) {
        $stats = Get-Stats -Values @($results[$name])
        [pscustomobject]@{
            Point     = $name
            Median_ms = [int][math]::Round($stats.Median)
            Min_ms    = [int][math]::Round($stats.Min)
            Max_ms    = [int][math]::Round($stats.Max)
        }
    }
    Write-Host ("Summary (ms, " + $Runs + " runs):")
    $summary | Format-Table -AutoSize | Out-String | Write-Host
}
finally {
    if ($null -eq $previousBench) {
        Remove-Item Env:ANEMO_BENCH_FILE -ErrorAction SilentlyContinue
    } else {
        $env:ANEMO_BENCH_FILE = $previousBench
    }
    try { Stop-Anemo } catch { Write-Warning ("Could not close Anemo: " + $_) }
    Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
}
