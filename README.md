# C Minor Compiler

# ID: 232-115-061 , Section: B

A course-profile C Minor compiler implemented in Python 3 using only the standard library. It includes a handwritten scanner and parser, semantic analysis, an independently inspectable three-address student IR, LLVM IR lowering, deterministic stage dumps, and an LLVM llc driver.

The implementation language is Python; the source language is C Minor. This is not an ISO C compiler.

## Requirements

- Python 3.10 or newer.
- Linux x86-64 for native output.
- LLVM 23 llc for the selected backend.
- GNU assembler and GCC driver to assemble, link, and run generated output.

Frontend checks and stage dumps work without LLVM. Native assembly generation reports BACKEND_ERROR if neither llc-23 nor llc is on PATH. C Minor source is never passed to GCC or Clang.

## Windows setup

The stage demonstration works on Windows with Python installed. Double-click run_demo.bat to save a timestamped set of tokens, AST, symbols, student IR, LLVM IR, and backend status under workflow-output. Open that run folder's README.txt first.

For the required Linux-target assembly and executable workflow, install WSL 2 with Ubuntu. Open Administrator PowerShell and run:

    wsl --install -d Ubuntu

Restart if requested. In Ubuntu, install Python, GNU tools, and the LLVM 23 backend. See docs/DEPENDENCIES.md for the LLVM repository setup and exact commands.

## Linux build and execution

In WSL or Linux, from the project directory:

    python3 -m py_compile cminorcc.py
    python3 -m unittest discover -s tests -v
    python3 cminorcc.py --capabilities
    python3 cminorcc.py --check examples/factorial.cm
    python3 cminorcc.py examples/factorial.cm -o factorial.s
    gcc -c factorial.s -o factorial.o
    gcc -no-pie factorial.o -o factorial
    ./factorial
    echo $?

The program's process exit status should be 0. Repeat for examples/loops.cm and examples/void_call.cm. See docs/DEPENDENCIES.md for dependency setup.

## Driver

    cminorcc [--backend=llvm] source.cm [-o output.s]
    cminorcc --check source.cm
    cminorcc --dump-tokens source.cm
    cminorcc --dump-ast source.cm
    cminorcc --dump-symbols source.cm
    cminorcc --dump-ir source.cm
    cminorcc --emit-backend-ir source.cm [-o output.ll]
    cminorcc --capabilities
    cminorcc --help
    cminorcc --version

The Windows launcher is cminorcc.bat. In WSL, use python3 cminorcc.py or make the cminorcc launcher executable with chmod +x cminorcc.

Exit status: 0 on success, 1 on source/I/O/backend error, 2 on command misuse. Diagnostics go to stderr; dumps and LLVM IR go to stdout unless an output path is supplied. Exactly one .cm or .c source file is accepted. Existing assembly is replaced only after successful llc completion.

## Language profile

Supports signed 32-bit int and void-return functions, prototypes, 0–6 parameters, direct calls and recursion; local scalar declarations and shadowing; blocks, if/else, while, for, break, continue, return, expression and empty statements. Operators: unary + - !, arithmetic + - * / %, comparisons, equality, short-circuit && ||, and assignment =. Binary operands and arguments evaluate left to right; assignment evaluates its right side before the store.

Exactly one int main(void) is required. Prototypes use (void) for zero parameters and calls use f(). Each declared function needs one compatible definition in the file. Every int function ends with a top-level return expression. Globals, external functions, I/O builtins, preprocessing, pointers, arrays, strings, floating point and extra operators are excluded.

Enforced resource limits are 32 KiB source, 4,000 tokens, 16 block/expression nesting levels, 32 distinct function names, 6 parameters per function, 64 local declarations per block, and 2,048 source characters per line. Exceeding a limit produces a controlled error. Runtime behavior is undefined for signed overflow, division by zero, INT_MIN/-1 and uninitialized reads.

## Architecture

1. Lexer scans ASCII, tracks source locations and rejects preprocessing, line splicing and unsupported forms.
2. Parser is handwritten recursive descent with precedence climbing and source-spanned AST nodes.
3. Semantics checks signatures, declaration visibility, lexical scopes, lvalues, calls, loop control, returns and main.
4. IR emits labeled three-address code separate from LLVM; --dump-ir exposes it.
5. lower_llvm translates student IR; llc receives only generated LLVM IR and emits assembly.

## Reproducibility and reports

    python3 -m unittest discover -s tests -v

See docs/LANGUAGE.md for the grammar, docs/DEPENDENCIES.md for tool sources and setup, docs/DEVELOPER_REPORT.md for architecture, docs/VIVA_WALKTHROUGH.md for code pointers and rehearsal notes, docs/TRACEABILITY.md for individual SRS records, docs/TEST_RESULTS.md for observed checks, and docs/PROVENANCE.md for reused software and AI-assistance disclosure. Students should review and disclose the implementation under their course integrity rules.
