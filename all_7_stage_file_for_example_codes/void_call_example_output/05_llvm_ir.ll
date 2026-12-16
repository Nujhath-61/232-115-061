; C Minor LLVM IR generated from independent student IR
target triple = "x86_64-pc-linux-gnu"

define void @noop() {
entry:
  ret void
}

define i32 @add(i32 %arg0, i32 %arg1) {
entry:
  %v0 = alloca i32, align 4
  %v1 = alloca i32, align 4
  store i32 %arg0, ptr %v0, align 4
  store i32 %arg1, ptr %v1, align 4
  %t0 = load i32, ptr %v0, align 4
  %t1 = load i32, ptr %v1, align 4
  %t2 = add i32 %t0, %t1
  ret i32 %t2
}

define i32 @main() {
entry:
  call void @noop()
  %t0 = call i32 @add(i32 19, i32 23)
  %r0 = icmp ne i32 %t0, 42
  %t1 = zext i1 %r0 to i32
  %r1 = icmp ne i32 %t1, 0
  br i1 %r1, label %L0, label %L1
L0:
  ret i32 1
L1:
  ret i32 0
}
