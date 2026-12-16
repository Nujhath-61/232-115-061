	.att_syntax
	.file	"input.ll"
	.text
	.globl	noop                            # -- Begin function noop
	.p2align 4, 0x90
	.type	noop,@function
noop:                                   # @noop
	.cfi_startproc
# %bb.0:                                # %entry
	retq
.Lfunc_end0:
	.size	noop, .Lfunc_end0-noop
	.cfi_endproc
                                        # -- End function
	.globl	add                             # -- Begin function add
	.p2align 4, 0x90
	.type	add,@function
add:                                    # @add
	.cfi_startproc
# %bb.0:                                # %entry
	movl	%edi, -4(%rsp)
	movl	%esi, -8(%rsp)
	movl	-4(%rsp), %eax
	addl	-8(%rsp), %eax
	retq
.Lfunc_end1:
	.size	add, .Lfunc_end1-add
	.cfi_endproc
                                        # -- End function
	.globl	main                            # -- Begin function main
	.p2align 4, 0x90
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:                                # %entry
	pushq	%rax
	.cfi_def_cfa_offset 16
	callq	noop@PLT
	movl	$19, %edi
	movl	$23, %esi
	callq	add@PLT
	cmpl	$42, %eax
	setne	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB2_2
# %bb.1:                                # %L0
	movl	$1, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.LBB2_2:                                # %L1
	.cfi_def_cfa_offset 16
	xorl	%eax, %eax
	popq	%rcx
	.cfi_def_cfa_offset 8
	retq
.Lfunc_end2:
	.size	main, .Lfunc_end2-main
	.cfi_endproc
                                        # -- End function
	.section	".note.GNU-stack","",@progbits
