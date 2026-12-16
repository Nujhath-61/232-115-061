	.att_syntax
	.file	"input.ll"
	.text
	.globl	main                            # -- Begin function main
	.p2align 4, 0x90
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:                                # %entry
	pushq	%rax
	.cfi_def_cfa_offset 16
	movl	$5, %edi
	callq	fact@PLT
	cmpl	$120, %eax
	setne	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_2
# %bb.1:                                # %L0
	movl	$1, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.LBB0_2:                                # %L1
	.cfi_def_cfa_offset 16
	xorl	%eax, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end0:
	.size	main, .Lfunc_end0-main
	.cfi_endproc
                                        # -- End function
	.globl	fact                            # -- Begin function fact
	.p2align 4, 0x90
	.type	fact,@function
fact:                                   # @fact
	.cfi_startproc
# %bb.0:                                # %entry
	pushq	%rax
	.cfi_def_cfa_offset 16
	movl	%edi, 4(%rsp)
	cmpl	$1, 4(%rsp)
	setle	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB1_2
# %bb.1:                                # %L0
	movl	$1, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.LBB1_2:                                # %L1
	.cfi_def_cfa_offset 16
	movl	4(%rsp), %eax
	movl	%eax, (%rsp)                    # 4-byte Spill
	movl	4(%rsp), %edi
	subl	$1, %edi
	callq	fact@PLT
	movl	%eax, %ecx
	movl	(%rsp), %eax                    # 4-byte Reload
	imull	%ecx, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end1:
	.size	fact, .Lfunc_end1-fact
	.cfi_endproc
                                        # -- End function
	.section	".note.GNU-stack","",@progbits
