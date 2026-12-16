; C Minor LLVM IR generated from independent student IR
target triple = "x86_64-pc-linux-gnu"

define i32 @main() {
entry:
  %v0 = alloca i32, align 4
  %t0 = add i32 2, 3
  store i32 %t0, ptr %v0, align 4
  %t1 = load i32, ptr %v0, align 4
  ret i32 %t1
}
