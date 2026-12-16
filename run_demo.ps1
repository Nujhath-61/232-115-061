$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$sample = Join-Path $root "examples\loops.cm"
$compiler = Join-Path $root "cminorcc.bat"
$runName = Get-Date -Format "yyyyMMdd-HHmmss"
$outDir = Join-Path $root ("workflow-output\run-" + $runName)
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
Push-Location $root
try {
    Copy-Item -LiteralPath $sample -Destination (Join-Path $outDir "00_source.cm")

    & $compiler --check $sample 1> $null 2> (Join-Path $outDir "00_check_stderr.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "Frontend check failed. See 00_check_stderr.txt."
    }
    Set-Content -LiteralPath (Join-Path $outDir "00_check_result.txt") -Value "PASS: source passed lexical, syntax, and semantic analysis."

    $stages = @(
        @{ Args = @("--dump-tokens", $sample); File = "01_tokens.txt" },
        @{ Args = @("--dump-ast", $sample); File = "02_ast.txt" },
        @{ Args = @("--dump-symbols", $sample); File = "03_symbols.txt" },
        @{ Args = @("--dump-ir", $sample); File = "04_student_ir.txt" },
        @{ Args = @("--emit-backend-ir", $sample); File = "05_llvm_ir.ll" }
    )
    foreach ($stage in $stages) {
        $target = Join-Path $outDir $stage.File
        $err = Join-Path $outDir ($stage.File + ".stderr.txt")
        $stageArgs = $stage.Args
        & $compiler @stageArgs 1> $target 2> $err
        if ($LASTEXITCODE -ne 0) {
            throw ("Stage failed: " + $stage.File + ". See " + [IO.Path]::GetFileName($err))
        }
    }

    $assembly = Join-Path $outDir "06_assembly.s"
    $nativeOut = Join-Path $outDir "06_backend_stdout.txt"
    $nativeErr = Join-Path $outDir "06_backend_stderr.txt"
    $savedErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $compiler $sample "-o" $assembly 1> $nativeOut 2> $nativeErr
        $backendExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $savedErrorAction
    }
    if ($backendExit -eq 0) {
        $status = "PASS: LLVM llc produced Linux x86-64 assembly at 06_assembly.s."
    } else {
        $status = "NOT AVAILABLE: assembly generation needs LLVM llc-23 or llc on PATH. See 06_backend_stderr.txt."
    }
    Set-Content -LiteralPath (Join-Path $outDir "06_assembly_status.txt") -Value $status
    Set-Content -LiteralPath (Join-Path $outDir "07_native_run_status.txt") -Value "Object linking and execution target Linux x86-64. Use the commands in README.md from Linux or WSL."

    $summary = @"
C Minor workflow output
Sample: examples/loops.cm
Frontend: PASS
Backend: $status
Output files: tokens, AST, symbols, student IR, LLVM IR, and backend status.
Native object/link/run steps: Linux x86-64 required; see 07_native_run_status.txt.
"@
    Set-Content -LiteralPath (Join-Path $outDir "README.txt") -Value $summary
    Write-Output "Workflow output saved to: $outDir"
    Write-Output $status
} finally {
    Pop-Location
}
