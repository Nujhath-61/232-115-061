	.att_syntax
	.file	"input.ll"
	.text
	.globl	main                            # -- Begin function main
	.p2align 4, 0x90
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:                                # %entry
	movl	$3, %eax
	addl	$2, %eax
	movl	%eax, -4(%rsp)
	movl	-4(%rsp), %eax
	retq
.Lfunc_end0:
	.size	main, .Lfunc_end0-main
	.cfi_endproc
                                        # -- End function
	.section	".note.GNU-stack","",@progbits
