; C Minor LLVM IR generated from independent student IR
target triple = "x86_64-pc-linux-gnu"

define i32 @main() {
entry:
  %t0 = call i32 @fact(i32 5)
  %r0 = icmp ne i32 %t0, 120
  %t1 = zext i1 %r0 to i32
  %r1 = icmp ne i32 %t1, 0
  br i1 %r1, label %L0, label %L1
L0:
  ret i32 1
L1:
  ret i32 0
}

define i32 @fact(i32 %arg0) {
entry:
  %v0 = alloca i32, align 4
  store i32 %arg0, ptr %v0, align 4
  %t0 = load i32, ptr %v0, align 4
  %r0 = icmp sle i32 %t0, 1
  %t1 = zext i1 %r0 to i32
  %r1 = icmp ne i32 %t1, 0
  br i1 %r1, label %L0, label %L1
L0:
  ret i32 1
L1:
  %t2 = load i32, ptr %v0, align 4
  %t3 = load i32, ptr %v0, align 4
  %t4 = sub i32 %t3, 1
  %t5 = call i32 @fact(i32 %t4)
  %t6 = mul i32 %t2, %t5
  ret i32 %t6
}
