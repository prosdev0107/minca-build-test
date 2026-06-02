# Test POST /extract against sample files and error cases.
# Usage:
#   .\scripts\test_extract.ps1
#   $env:BASE_URL = "http://127.0.0.1:8000"; .\scripts\test_extract.ps1
#
# Start the server first:
#   uvicorn app.main:app --reload

$ErrorActionPreference = "Stop"

$BaseUrl = if ($env:BASE_URL) { $env:BASE_URL } else { "http://localhost:8000" }
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Sample = Join-Path $Root "sample_data"

function Format-Json {
    param([string]$Text)
    if ([string]::IsNullOrWhiteSpace($Text)) { return }
    try {
        $Text | ConvertFrom-Json | ConvertTo-Json -Depth 20
    } catch {
        $Text
    }
}

function Invoke-Extract {
    param(
        [string]$Name,
        [string]$FilePath,
        [int]$ExpectStatus = 200
    )

    Write-Host ""
    Write-Host "========== $Name (expect HTTP $ExpectStatus) =========="

    $response = curl.exe -s -w "`n%{http_code}" -X POST "$BaseUrl/extract" -F "file=@$FilePath"
    $lines = $response -split "`n"
    $httpCode = $lines[-1]
    $body = ($lines[0..($lines.Length - 2)] -join "`n").Trim()

    Write-Host "HTTP $httpCode"
    if ($body) { Format-Json $body }

    if ([int]$httpCode -ne $ExpectStatus) {
        throw "FAILED: expected $ExpectStatus got $httpCode"
    }
}

function Invoke-ExtractBytes {
    param(
        [string]$Name,
        [string]$Filename,
        [byte[]]$Content,
        [int]$ExpectStatus = 422
    )

    Write-Host ""
    Write-Host "========== $Name (expect HTTP $ExpectStatus) =========="

    $tempFile = [System.IO.Path]::GetTempFileName()
    try {
        [System.IO.File]::WriteAllBytes($tempFile, $Content)
        $uploadName = switch -Wildcard ($Filename) {
            "*.xlsx" { $tempFile + ".xlsx" }
            "*.txt"  { $tempFile + ".txt" }
            default  { $tempFile + ".csv" }
        }
        Copy-Item $tempFile $uploadName -Force

        $response = curl.exe -s -w "`n%{http_code}" -X POST "$BaseUrl/extract" -F "file=@$uploadName;filename=$Filename"
        $lines = $response -split "`n"
        $httpCode = $lines[-1]
        $body = ($lines[0..($lines.Length - 2)] -join "`n").Trim()

        Write-Host "HTTP $httpCode"
        if ($body) { Format-Json $body }

        if ([int]$httpCode -ne $ExpectStatus) {
            throw "FAILED: expected $ExpectStatus got $httpCode"
        }
    } finally {
        Remove-Item $tempFile -ErrorAction SilentlyContinue
        Remove-Item ($tempFile + ".csv") -ErrorAction SilentlyContinue
        Remove-Item ($tempFile + ".txt") -ErrorAction SilentlyContinue
        Remove-Item ($tempFile + ".xlsx") -ErrorAction SilentlyContinue
    }
}

Write-Host "Health check..."
Format-Json (curl.exe -s "$BaseUrl/health")

Invoke-Extract -Name "easy.csv" -FilePath (Join-Path $Sample "easy.csv")
Invoke-Extract -Name "hard.csv" -FilePath (Join-Path $Sample "hard.csv")
Invoke-Extract -Name "medium.xlsx" -FilePath (Join-Path $Sample "medium.xlsx")

Invoke-ExtractBytes -Name "empty file" -Filename "empty.csv" -Content @()
Invoke-ExtractBytes -Name "unsupported format" -Filename "fleet.txt" -Content ([Text.Encoding]::UTF8.GetBytes("hello"))

Write-Host ""
Write-Host "All curl tests passed."
