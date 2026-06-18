param(
    [ValidateSet("help", "start", "stop", "update", "build", "check", "publish", "keywords", "open", "env")]
    [string]$Action = "help",
    [switch]$Overwrite,
    [int]$Limit = 0
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "== $Message" -ForegroundColor Cyan
}

function Get-HugoPath {
    $command = Get-Command hugo -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $wingetPackages = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $wingetPackages) {
        $hugo = Get-ChildItem -Path $wingetPackages -Recurse -Filter hugo.exe -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "Hugo\.Hugo\.Extended" } |
            Sort-Object LastWriteTime -Descending |
            Select-Object -First 1
        if ($hugo) {
            return $hugo.FullName
        }
    }

    throw "Hugo Extended was not found. Install it or restart PowerShell."
}

function Invoke-Hugo {
    param([string[]]$Arguments)
    $hugo = Get-HugoPath
    & $hugo @Arguments
}

function Invoke-ArticleGeneration {
    $arguments = @("scripts\generate_articles.py")
    if ($Overwrite) {
        $arguments += "--overwrite"
    }
    if ($Limit -gt 0) {
        $arguments += @("--limit", "$Limit")
    }
    & python @arguments
}

function Test-GitIdentity {
    $name = git config user.name 2>$null
    $email = git config user.email 2>$null
    return -not [string]::IsNullOrWhiteSpace($name) -and -not [string]::IsNullOrWhiteSpace($email)
}

function Test-GitOrigin {
    $origin = git remote get-url origin 2>$null
    return $LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($origin)
}

function Show-Help {
    Write-Host "Best Product Blog - simple commands" -ForegroundColor Green
    Write-Host ""
    Write-Host "Daily use:"
    Write-Host "  .\blog.cmd keywords       Edit keywords.csv"
    Write-Host "  .\blog.cmd update         Generate new articles and build the site"
    Write-Host "  .\blog.cmd start          Preview locally at http://localhost:1313"
    Write-Host "  .\blog.cmd publish        Generate, build, commit, and push if origin exists"
    Write-Host ""
    Write-Host "Setup:"
    Write-Host "  .\blog.cmd env            Create/open .env for OPENAI_API_KEY"
    Write-Host "  .\blog.cmd check          Check tools and project status"
    Write-Host ""
    Write-Host "Options:"
    Write-Host "  .\blog.cmd update -Limit 1"
    Write-Host "  .\blog.cmd update -Overwrite"
}

function Run-Update {
    Write-Step "Generate articles"
    Invoke-ArticleGeneration

    Write-Step "Build Hugo site"
    Invoke-Hugo @("--gc", "--minify")

    Write-Host ""
    Write-Host "Done. New articles are in content/posts/." -ForegroundColor Green
}

switch ($Action) {
    "help" {
        Show-Help
    }
    "env" {
        if (-not (Test-Path ".env")) {
            Copy-Item ".env.example" ".env"
            Write-Host "Created .env from .env.example"
        }
        if (Get-Command code -ErrorAction SilentlyContinue) {
            code ".env"
        } else {
            notepad ".env"
        }
    }
    "keywords" {
        if (Get-Command code -ErrorAction SilentlyContinue) {
            code "keywords.csv"
        } else {
            notepad "keywords.csv"
        }
    }
    "open" {
        Start-Process "http://localhost:1313"
    }
    "start" {
        Write-Step "Start local Hugo server"
        Write-Host "Open http://localhost:1313 . Press Ctrl+C here to stop."
        Invoke-Hugo @("server", "--bind", "127.0.0.1", "--port", "1313", "--baseURL", "http://127.0.0.1:1313/", "--disableFastRender")
    }
    "stop" {
        $connections = Get-NetTCPConnection -LocalPort 1313 -State Listen -ErrorAction SilentlyContinue
        if (-not $connections) {
            Write-Host "No Hugo server is listening on port 1313."
            return
        }
        foreach ($connection in $connections) {
            $process = Get-Process -Id $connection.OwningProcess -ErrorAction SilentlyContinue
            if ($process -and $process.ProcessName -eq "hugo") {
                Stop-Process -Id $process.Id -Force
                Write-Host "Stopped Hugo server PID $($process.Id)."
            }
        }
    }
    "update" {
        Run-Update
    }
    "build" {
        Write-Step "Build Hugo site"
        Invoke-Hugo @("--gc", "--minify")
    }
    "check" {
        Write-Step "Tool versions"
        git --version
        python --version
        Invoke-Hugo @("version")

        Write-Step "Project status"
        git status --short
    }
    "publish" {
        Run-Update

        Write-Step "Commit changes"
        git add .
        git diff --cached --quiet
        if ($LASTEXITCODE -eq 0) {
            Write-Host "No changes to commit."
            return
        }

        if (-not (Test-GitIdentity)) {
            Write-Host "Git user is not configured. Run these once:" -ForegroundColor Yellow
            Write-Host '  git config --global user.name "Your Name"'
            Write-Host '  git config --global user.email "you@example.com"'
            exit 1
        }

        $stamp = Get-Date -Format "yyyy-MM-dd HH:mm"
        git commit -m "Update SEO articles $stamp"

        if (Test-GitOrigin) {
            git push
        } else {
            Write-Host "Committed locally. Add a GitHub remote, then run .\blog.cmd publish again." -ForegroundColor Yellow
        }
    }
}
