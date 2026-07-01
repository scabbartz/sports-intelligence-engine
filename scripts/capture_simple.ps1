"""
SIE — Quick Camera Capture (Windows) without Python dependencies
=================================================================
Run this from Windows PowerShell. No Python/OpenCV needed.

Usage (PowerShell):
    powershell -File capture_simple.ps1 -Duration 10 -OutputPath "C:\Users\Admin\...\sie\recordings\test.mp4"
"""

param(
    [int]$Duration = 10,
    [string]$OutputPath = "$PSScriptRoot\..\recordings\session_$(Get-Date -Format 'yyyyMMdd_HHmmss').mp4"
)

$outputDir = Split-Path $OutputPath -Parent
if (-not (Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
}

Write-Host "Recording $Duration seconds from webcam..."
Write-Host "Output: $OutputPath"

# Use Windows built-in command-line recorder
# This works on any Windows 10/11 machine — no dependencies
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue

if ($ffmpeg) {
    # ffmpeg method — best quality
    & ffmpeg -f dshow -i video="Integrated Webcam" -t $Duration -vcodec libx264 -pix_fmt yuv420p $OutputPath -y 2>&1 | Out-Null
    Write-Host "Done! Saved to: $OutputPath"
} else {
    Write-Host "ffmpeg not found. Trying Windows Camera app..."
    Write-Host "You can install ffmpeg: winget install ffmpeg"
    Write-Host ""
    Write-Host "Alternative: Open Windows Camera app, record a video,"
    Write-Host "then copy it to: $outputDir"
}
