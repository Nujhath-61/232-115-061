	.att_syntax
	.file	"input.ll"
	.text
	.globl	main                            # -- Begin function main
	.p2align 4, 0x90
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:                                # %entry
	movl	$0, -4(%rsp)
	movl	$0, -8(%rsp)
	movl	$1, -12(%rsp)
.LBB0_1:                                # %L0
                                        # =>This Inner Loop Header: Depth=1
	cmpl	$5, -12(%rsp)
	setle	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_6
# %bb.2:                                # %L1
                                        #   in Loop: Header=BB0_1 Depth=1
	cmpl	$3, -12(%rsp)
	sete	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_4
# %bb.3:                                # %L4
                                        #   in Loop: Header=BB0_1 Depth=1
	jmp	.LBB0_5
.LBB0_4:                                # %L5
                                        #   in Loop: Header=BB0_1 Depth=1
	movl	$9, -16(%rsp)
	movl	-16(%rsp), %eax
	addl	$1, %eax
	movl	%eax, -16(%rsp)
	movl	-4(%rsp), %eax
	addl	-12(%rsp), %eax
	movl	%eax, -4(%rsp)
.LBB0_5:                                # %L2
                                        #   in Loop: Header=BB0_1 Depth=1
	movl	-12(%rsp), %eax
	addl	$1, %eax
	movl	%eax, -12(%rsp)
	jmp	.LBB0_1
.LBB0_6:                                # %L3
	jmp	.LBB0_9
# %bb.7:                                # %L8
	movl	$1, -8(%rsp)
	movl	$1, %eax
	cmpl	$0, %eax
	je	.LBB0_9
# %bb.8:                                # %L6
	movl	$1, %eax
	retq
.LBB0_9:                                # %L7
	movl	$1, %eax
	cmpl	$0, %eax
	jne	.LBB0_11
# %bb.10:                               # %L11
	movl	$2, -8(%rsp)
	movl	$2, %eax
	cmpl	$0, %eax
	je	.LBB0_12
.LBB0_11:                               # %L9
	jmp	.LBB0_12
.LBB0_12:                               # %L10
	cmpl	$12, -4(%rsp)
	setne	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_14
# %bb.13:                               # %L12
	movl	$1, %eax
	retq
.LBB0_14:                               # %L13
	cmpl	$0, -8(%rsp)
	setne	%al
	andb	$1, %al
	movzbl	%al, %eax
	cmpl	$0, %eax
	je	.LBB0_16
# %bb.15:                               # %L14
	movl	$1, %eax
	retq
.LBB0_16:                               # %L15
	xorl	%eax, %eax
	retq
.Lfunc_end0:
	.size	main, .Lfunc_end0-main
	.cfi_endproc
                                        # -- End function
	.section	".note.GNU-stack","",@progbits
