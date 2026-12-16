#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/workflow-output/final-acceptance"
mkdir -p "$out"

{
    python3 --version
    llc-23 --version | head -n 4
    as --version | head -n 1
    gcc --version | head -n 1
    uname -a
} > "$out/tool-versions.txt"

for sample in loops factorial void_call; do
    run="$out/$sample"
    mkdir -p "$run"
    cp "$root/examples/$sample.cm" "$run/00_source.cm"
    python3 "$root/cminorcc.py" --dump-tokens "$run/00_source.cm" > "$run/01_tokens.txt"
    python3 "$root/cminorcc.py" --dump-ast "$run/00_source.cm" > "$run/02_ast.txt"
    python3 "$root/cminorcc.py" --dump-symbols "$run/00_source.cm" > "$run/03_symbols.txt"
    python3 "$root/cminorcc.py" --dump-ir "$run/00_source.cm" > "$run/04_student_ir.txt"
    python3 "$root/cminorcc.py" --emit-backend-ir "$run/00_source.cm" -o "$run/05_llvm_ir.ll"
    "$root/cminorcc" "$run/00_source.cm" -o "$run/06_assembly.s"
    gcc -c "$run/06_assembly.s" -o "$run/07_object.o"
    gcc -no-pie "$run/07_object.o" -o "$run/$sample"
    if "$run/$sample"; then status=0; else status=$?; fi
    printf '%s exit status: %s\n' "$sample" "$status" > "$run/08_execution.txt"
    test "$status" -eq 0
done

for sample in lexical_error syntax_error semantic_error; do
    run="$out/diagnostics/$sample"
    mkdir -p "$run"
    cp "$root/examples/errors/$sample.cm" "$run/00_source.cm"
    if python3 "$root/cminorcc.py" --check "$run/00_source.cm" > "$run/01_diagnostic.txt" 2>&1; then status=0; else status=$?; fi
    printf 'compiler exit status: %s\n' "$status" >> "$run/01_diagnostic.txt"
    test "$status" -eq 1
    test ! -e "$run/00_source.s"
done

cat > "$out/README.txt" <<'EOF'
Verified C Minor acceptance artifacts

Positive folders show source -> tokens -> AST -> symbols -> student IR -> LLVM IR -> assembly -> object -> Linux executable. Each execution status is recorded in 08_execution.txt. loops exercises a loop and function call; factorial exercises recursion; void_call exercises a void function call.

diagnostics contains lexical, syntax, and semantic failures with source locations and nonzero compiler status. Invalid programs produce no .s file.

Tool versions and WSL kernel/target details are in tool-versions.txt. Recreate these artifacts by running: bash tests/capture_evidence.sh
EOF
