# C Minor Compiler Lab frontend

This is a local browser UI for teaching and demonstrating the compiler stages. It uses only Python's standard library and runs the compiler already in this repository. Start it in Ubuntu/WSL so the LLVM, GNU assembler, and linker stages are available.

## Start

In Ubuntu:

```bash
cd "/mnt/d/CC project"
python3 frontend_server.py
```

Keep that terminal open. In your Windows browser, visit:

```text
http://127.0.0.1:8000
```

Choose the loop or recursive-function example, or type a C Minor program, then select **Compile program**. The tabs show source, tokens, AST, symbols, student IR, LLVM IR, assembly, object, executable, and run status. If a stage fails, the diagnostic is shown in that stage.

## Evidence

Each compile saves its source and stage outputs in a timestamped directory under `workflow-output/frontend/`. The app reports the directory and the path for the selected stage. Native executable outputs are Linux ELF files and run inside WSL.

LLVM 23.1.8 may emit `.prefalign`, which GNU `as` does not accept. The compiler converts that alignment directive to GNU-compatible `.p2align` in its final `.s` output before the frontend assembles it.

Stop the local server with `Ctrl+C` in its terminal.
