<#
Deploy the chordchart web page to Google Cloud Run (see README, "Hosting on Google Cloud Run").

Usage:  .\deploy-cloudrun.ps1 -Project <your-project-id> [-Region us-central1] [-Service chordchart]

Needs the gcloud CLI, signed in (gcloud auth login), and a Google Cloud project with
billing turned on. Cloud Build builds the Dockerfile in Google Cloud: Docker is not
needed on this computer.
#>
param(
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$Region = "us-central1",
    [string]$Service = "chordchart"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Gcloud {
    & gcloud @args
    if ($LASTEXITCODE -ne 0) { throw "gcloud $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

Invoke-Gcloud config set project $Project
Write-Host "Turning on the Cloud Run, Cloud Build and Artifact Registry APIs (first time only)..."
Invoke-Gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

# Limits:
#   2 GiB / 2 CPUs   PyTorch and the BTC model need about 2 GB.
#   MAX_MB=30        Cloud Run refuses requests over 32 MiB.
#   timeout 600      a long song can take a few minutes on a cold instance.
#   concurrency 4    page and script loads can share an instance with one analysis;
#   MAX_JOBS=1       a second upload to a busy instance is told to try again.
#   max-instances 2  caps the bill if the page gets busy.
#   min-instances 0  nothing runs (or is billed) while nobody uses it.
Invoke-Gcloud run deploy $Service `
    --source . `
    --region $Region `
    --allow-unauthenticated `
    --memory 2Gi --cpu 2 --cpu-boost `
    --timeout 600 `
    --concurrency 4 `
    --min-instances 0 --max-instances 2 `
    --set-env-vars "MAX_MB=30,MAX_JOBS=1"

$url = (& gcloud run services describe $Service --region $Region --format "value(status.url)")
Write-Host ""
Write-Host "chordchart is live at: $url"
Write-Host "Put that address in APP_URL near the top of docs/index.html, then commit and push."
