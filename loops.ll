; C Minor LLVM IR generated from independent student IR
target triple = "x86_64-pc-linux-gnu"

define i32 @main() {
entry:
  %v0 = alloca i32, align 4
  %v1 = alloca i32, align 4
  %v2 = alloca i32, align 4
  %v3 = alloca i32, align 4
  store i32 0, ptr %v0, align 4
  store i32 0, ptr %v1, align 4
  store i32 1, ptr %v2, align 4
  br label %L0
L0:
  %t0 = load i32, ptr %v2, align 4
  %r0 = icmp sle i32 %t0, 5
  %t1 = zext i1 %r0 to i32
  %r1 = icmp ne i32 %t1, 0
  br i1 %r1, label %L1, label %L3
L1:
  %t2 = load i32, ptr %v2, align 4
  %r2 = icmp eq i32 %t2, 3
  %t3 = zext i1 %r2 to i32
  %r3 = icmp ne i32 %t3, 0
  br i1 %r3, label %L4, label %L5
L4:
  br label %L2
L5:
  store i32 9, ptr %v3, align 4
  %t4 = load i32, ptr %v3, align 4
  %t5 = add i32 %t4, 1
  store i32 %t5, ptr %v3, align 4
  %t6 = load i32, ptr %v0, align 4
  %t7 = load i32, ptr %v2, align 4
  %t8 = add i32 %t6, %t7
  store i32 %t8, ptr %v0, align 4
  br label %L2
L2:
  %t9 = load i32, ptr %v2, align 4
  %t10 = add i32 %t9, 1
  store i32 %t10, ptr %v2, align 4
  br label %L0
L3:
  %r4 = icmp ne i32 0, 0
  br i1 %r4, label %L8, label %L7
L8:
  store i32 1, ptr %v1, align 4
  %r5 = icmp ne i32 1, 0
  br i1 %r5, label %L6, label %L7
L6:
  ret i32 1
L7:
  %r6 = icmp ne i32 1, 0
  br i1 %r6, label %L9, label %L11
L11:
  store i32 2, ptr %v1, align 4
  %r7 = icmp ne i32 2, 0
  br i1 %r7, label %L9, label %L10
L9:
  br label %L10
L10:
  %t11 = load i32, ptr %v0, align 4
  %r8 = icmp ne i32 %t11, 12
  %t12 = zext i1 %r8 to i32
  %r9 = icmp ne i32 %t12, 0
  br i1 %r9, label %L12, label %L13
L12:
  ret i32 1
L13:
  %t13 = load i32, ptr %v1, align 4
  %r10 = icmp ne i32 %t13, 0
  %t14 = zext i1 %r10 to i32
  %r11 = icmp ne i32 %t14, 0
  br i1 %r11, label %L14, label %L15
L14:
  ret i32 1
L15:
  ret i32 0
}
