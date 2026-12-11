param(
    [ValidateRange(1, 20)]
    [int]$MaxIterations = 1,

    [ValidateRange(1, 100)]
    [int]$MaxTurns = 30
)

$ErrorActionPreference = "Stop"
$RepoRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$TaskFile = Join-Path $RepoRoot ".ralph\TASKS.md"

function Invoke-Git {
    param([string[]]$GitArguments)

    $result = & git -C $RepoRoot @GitArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Git command failed: git $($GitArguments -join ' ')"
    }
    return $result
}

function Invoke-NativeCaptured {
    # Runs a native command and captures stdout and stderr as plain text.
    # Windows PowerShell 5.1 turns redirected stderr lines into ErrorRecords, which
    # $ErrorActionPreference = "Stop" would treat as fatal, so relax it for this call.
    param([string]$Command, [string[]]$Arguments)

    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $lines = & $Command @Arguments 2>&1 | ForEach-Object { "$_" }
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    return [pscustomobject]@{
        Output   = ($lines -join [Environment]::NewLine)
        ExitCode = $exitCode
    }
}

function Invoke-ProjectPython {
    param([string[]]$PythonArguments)

    if ($script:PythonLauncher -eq "py") {
        & $script:PythonCommand -3 @PythonArguments
    } else {
        & $script:PythonCommand @PythonArguments
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Validation failed: $($PythonArguments -join ' ')"
    }
}

if (-not (Test-Path -LiteralPath $TaskFile)) {
    throw "Task queue not found: $TaskFile"
}

$repoCheck = Invoke-NativeCaptured "git" @("-C", $RepoRoot, "rev-parse", "--show-toplevel")
if ($repoCheck.ExitCode -ne 0) {
    throw "This folder is not a Git repository. Initialize Git, make a baseline commit, then create a ralph/ branch. See .ralph\WORKFLOW.md."
}
if ([System.IO.Path]::GetFullPath($repoCheck.Output.Trim()) -ne $RepoRoot) {
    throw "Run this script from the Git repository root: $RepoRoot"
}

$branch = (Invoke-Git @("branch", "--show-current")).Trim()
if (-not $branch.StartsWith("ralph/")) {
    throw "Refusing to run on '$branch'. Create and switch to a dedicated branch named ralph/<work-name> first."
}

$claudeCommand = Get-Command claude -ErrorAction SilentlyContinue
if (-not $claudeCommand) {
    throw "Claude Code CLI was not found on PATH. Install and authenticate Claude Code, then retry."
}
$ClaudePath = $claudeCommand.Source

$venvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $venvPython) {
    $script:PythonCommand = $venvPython
    $script:PythonLauncher = "venv"
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $script:PythonCommand = (Get-Command py).Source
    $script:PythonLauncher = "py"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $script:PythonCommand = (Get-Command python).Source
    $script:PythonLauncher = "python"
} else {
    throw "Python 3 was not found. Set up the project environment using setup.bat, then retry."
}

for ($iteration = 1; $iteration -le $MaxIterations; $iteration++) {
    $status = Invoke-Git @("status", "--porcelain")
    if ($status) {
        throw "The worktree must be clean before each iteration. Review or commit existing changes before retrying."
    }

    $taskLines = Get-Content -LiteralPath $TaskFile
    $pendingLine = $taskLines | Where-Object { $_ -match '^\s*-\s+\[\s\]\s+(.+?)\s*$' } | Select-Object -First 1
    if (-not $pendingLine) {
        Write-Host "No pending tasks in .ralph\TASKS.md."
        break
    }
    $null = $pendingLine -match '^\s*-\s+\[\s\]\s+(.+?)\s*$'
    $taskTitle = $Matches[1].Trim()

    $workflow = Get-Content -LiteralPath (Join-Path $RepoRoot ".ralph\WORKFLOW.md") -Raw
    $prompt = @"
Read Agents.md and .ralph/WORKFLOW.md before changing files.

Complete exactly this first pending task from .ralph/TASKS.md:
$taskTitle

Follow the project instructions. Inspect relevant code before editing, add or update focused tests, and run the relevant checks. Do not commit, push, change branches, or discard files. Mark this exact task [x] only after the implementation and relevant tests pass. Do not start another task.

If complete, end your response with the exact line:
RALPH_STATUS: COMPLETE

If blocked or any relevant test fails, leave the task unchecked and end with:
RALPH_STATUS: BLOCKED

Workflow reference:
$workflow
"@

    Write-Host "Ralph iteration $iteration/$MaxIterations - $taskTitle"
    $allowedTools = @(
        "Read", "Edit", "Write", "Glob", "Grep",
        "Bash(python -m compileall:*)", "Bash(py -3 -m compileall:*)",
        "Bash(python -m unittest:*)", "Bash(py -3 -m unittest:*)",
        "Bash(python chordchart.py:*)", "Bash(py -3 chordchart.py:*)",
        "Bash(git status:*)", "Bash(git diff:*)"
    )
    $claudeArgs = @("-p", $prompt, "--output-format", "text", "--max-turns", "$MaxTurns", "--allowedTools") + $allowedTools
    # When the project venv exists, put it first on PATH for the agent so the
    # python/unittest commands it runs use the project's dependencies.
    $savedPath = $env:PATH
    $savedVirtualEnv = $env:VIRTUAL_ENV
    if ($script:PythonLauncher -eq "venv") {
        $env:VIRTUAL_ENV = Join-Path $RepoRoot ".venv"
        $env:PATH = (Join-Path $RepoRoot ".venv\Scripts") + [System.IO.Path]::PathSeparator + $env:PATH
    }
    Push-Location $RepoRoot
    try {
        $agentRun = Invoke-NativeCaptured $ClaudePath $claudeArgs
        $agentOutput = $agentRun.Output
        $agentExitCode = $agentRun.ExitCode
    } finally {
        Pop-Location
        $env:PATH = $savedPath
        $env:VIRTUAL_ENV = $savedVirtualEnv
    }
    Write-Host $agentOutput
    if ($agentExitCode -ne 0) {
        throw "Claude Code exited with code $agentExitCode. Changes, if any, were left for inspection."
    }
    if ($agentOutput -notmatch '(?m)^RALPH_STATUS: COMPLETE\s*$') {
        throw "Claude did not report a completed task. No commit was created; inspect the worktree before retrying."
    }

    $completedPattern = '^\s*-\s+\[x\]\s+' + [regex]::Escape($taskTitle) + '\s*$'
    if (-not (Select-String -LiteralPath $TaskFile -Pattern $completedPattern)) {
        throw "The task was not marked complete exactly as queued. No commit was created."
    }

    Push-Location $RepoRoot
    try {
        Invoke-ProjectPython @("-m", "compileall", "-q", "chordchart.py", "chordlib")
        Invoke-ProjectPython @("-m", "unittest", "discover", "-v")
        Invoke-ProjectPython @("chordchart.py", "--help")
    } finally {
        Pop-Location
    }

    Invoke-Git @("add", "--all") | Out-Null
    Invoke-Git @("diff", "--cached", "--check") | Out-Null
    & git -C $RepoRoot diff --cached --quiet
    $diffExitCode = $LASTEXITCODE
    if ($diffExitCode -eq 0) {
        throw "The task completed without producing a commit-worthy change."
    }
    if ($diffExitCode -ne 1) {
        throw "Unable to inspect staged changes."
    }

    Invoke-Git @("commit", "-m", "ralph: $taskTitle") | Out-Host
    Write-Host "Committed passing iteration: $taskTitle"
}
