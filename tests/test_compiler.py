import tempfile
import time
import unittest
import os
import subprocess
import sys
import io
from contextlib import redirect_stderr
from unittest.mock import patch
from pathlib import Path

import cminorcc
from cminorcc import CompileError, compile_source, lower_llvm, dump_ir, dump_symbols, ast_dump, Lexer, KEYWORDS, C_RESERVED, Ins, gnu_compatible_assembly

ROOT = Path(__file__).resolve().parents[1]

def check_source(text):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"case.cm"
        p.write_text(text,encoding="ascii")
        return compile_source(str(p))

class CompilerCases(unittest.TestCase):
    def test_lexical_identifiers_keywords_reserved_words_and_locations(self):
        source="_alpha A9 x_2 int void if else while for break continue return"
        tokens=Lexer(source,"source.cm").scan()[:-1]
        self.assertEqual([(t.kind,t.value) for t in tokens], [
            ("ID","_alpha"),("ID","A9"),("ID","x_2"),
            ("INT","int"),("VOID","void"),("IF","if"),("ELSE","else"),
            ("WHILE","while"),("FOR","for"),("BREAK","break"),
            ("CONTINUE","continue"),("RETURN","return")])
        self.assertEqual(set(KEYWORDS),{"int","void","if","else","while","for","break","continue","return"})
        for word in sorted(C_RESERVED):
            with self.subTest(reserved=word), self.assertRaises(CompileError) as cm:
                Lexer(word,"reserved.cm").scan()
            self.assertEqual(cm.exception.code,"UNSUPPORTED_FEATURE")
        located=Lexer("int\r\n  value;","dir/sample.cm").scan()
        self.assertEqual((located[0].file,located[0].line,located[0].col),("dir/sample.cm",1,1))
        self.assertEqual((located[1].file,located[1].line,located[1].col),("dir/sample.cm",2,3))

    def test_lexical_integer_literal_profile(self):
        for literal in ("0","1","2147483647"):
            with self.subTest(valid=literal):
                t=Lexer(literal,"n.cm").scan()[0]
                self.assertEqual((t.kind,t.value),("INT",literal))
        for literal in ("00","012","0x10","0b10","4u","1.0","2147483648"):
            with self.subTest(invalid=literal), self.assertRaises(CompileError) as cm:
                Lexer(literal,"n.cm").scan()
            self.assertEqual(cm.exception.code,"UNSUPPORTED_FEATURE")
        with self.assertRaises(CompileError) as cm: Lexer("-2147483648","n.cm").scan()
        self.assertEqual(cm.exception.code,"UNSUPPORTED_FEATURE")

    def test_lexical_whitespace_comments_and_boundaries(self):
        src="int\tmain(void) {\vint\fx;\r\n// comment to EOF"
        toks=Lexer(src,"comments.cm").scan()
        self.assertEqual([t.value for t in toks[:-1]],["int","main","(","void",")","{","int","x",";"])
        self.assertEqual([t.value for t in Lexer("a/**/b","boundary.cm").scan()[:-1]],["a","b"])
        self.assertEqual([t.value for t in Lexer("int main(void){return 0; /* # %: */}","c.cm").scan()[:-1]][-2:],[";","}"])
        with self.assertRaises(CompileError) as cm: Lexer("/* no close","comment.cm").scan()
        self.assertEqual(cm.exception.code,"LEXICAL_ERROR")
        with self.assertRaises(CompileError): Lexer("a\rb","cr.cm").scan()

    def test_lexical_operators_longest_match_and_directive_positions(self):
        supported=("+","-","*","/","%","<","<=",">",">=","==","!=","!","&&","||","=")
        self.assertEqual([t.value for t in Lexer(" ".join(supported),"ops.cm").scan()[:-1]],list(supported))
        for op in ("++","--","+=","<<","?","<<="):
            with self.subTest(unsupported=op), self.assertRaises(CompileError) as cm: Lexer(op,"ops.cm").scan()
            self.assertEqual(cm.exception.code,"UNSUPPORTED_FEATURE")
        for directive in ("#include <x>","  #include <x>","/*comment*/ #include <x>","%:define X"):
            with self.subTest(directive=directive), self.assertRaises(CompileError) as cm: Lexer(directive,"d.cm").scan()
            self.assertEqual(cm.exception.code,"UNSUPPORTED_PREPROCESSING_DIRECTIVE")
        for marker in ("#","%:"):
            with self.subTest(marker=marker), self.assertRaises(CompileError) as cm: Lexer("x "+marker,"d.cm").scan()
            self.assertEqual(cm.exception.code,"LEXICAL_ERROR")
        self.assertEqual([t.value for t in Lexer("/* # %: */ int","d.cm").scan()[:-1]],["int"])

    def test_lexical_splicing_unicode_and_controlled_invalid_tokens(self):
        for splice in (chr(92)+"\n", chr(92)+"\r\n"): 
            with self.subTest(splice=repr(splice)), self.assertRaises(CompileError) as cm: Lexer("a"+splice+"b","s.cm").scan()
            self.assertEqual(cm.exception.code,"UNSUPPORTED_LINE_SPLICING")
        crlf=Lexer("a\r\nb","loc.cm").scan()
        self.assertEqual([(t.line,t.col) for t in crlf[:2]],[(1,1),(2,1)])
        for bad in ("é","@",'"x"',"'x'","/* open"):
            with self.subTest(bad=bad), self.assertRaises(CompileError): Lexer(bad,"bad.cm").scan()

    def test_positive_grammar_and_expressions(self):
        bodies = [
            "return 0;", "return 1;", "return 2147483647;", "return +2;",
            "return -2;", "return !0;", "return 1+2;", "return 4-2;",
            "return 2*3;", "return 8/2;", "return 8%3;", "return 1<2;",
            "return 1<=2;", "return 2>1;", "return 2>=1;", "return 1==1;",
            "return 1!=2;", "return 1&&2;", "return 0||2;", "return (1+2)*3;",
            "int x=1; return x;", "int x=1; x=2; return x;",
            "int x=1; int y=2; x=y=3; return x+y;",
            "if (1) return 0; return 1;", "while (0) ; return 0;",
            "for (;;) { break; } return 0;",
            "for (int i=0; i<2; i=i+1) { continue; } return 0;",
            "{ int x=1; { int x=2; x=x+1; } } return 0;",
            "int x=0; if (0 && (x=1)) ; return x;",
            "int x=0; if (1 || (x=1)) ; return x;",
            "return id(4);",
            "return add(19,23);",
            "int x=0; { ; } return x;",
            "if (1) { return 0; } else { return 1; } return 0;",
            "for (int i=0;;) { break; } return 0;",
            "int x=3; x=(x+2); return x;",
            "return 1+2*3<8==1;",
            "return 1-2-3;",
            "return 1||0&&0;",
            "return f();",
        ]
        for i,body in enumerate(bodies):
            prefix=""
            if "id(" in body: prefix="int id(int n); int id(int n) { return n; } "
            if "add(" in body: prefix="int add(int a,int b); int add(int a,int b) { return a+b; } "
            if "f()" in body: prefix="int f(void); int f(void) { return 1; } "
            with self.subTest(case=i,source=body):
                ts,ast,sem,ir=check_source(prefix+"int main(void) { "+body+" }")
                self.assertTrue(ir)

    def test_appendix_a_empty_program_parses_then_fails_semantic_main_rule(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"empty.cm"
            src.write_text("",encoding="ascii")
            with self.assertRaises(CompileError) as cm:
                compile_source(str(src))
            self.assertEqual(cm.exception.code,"TYPE_ERROR")
            self.assertNotEqual(cm.exception.code,"SYNTAX_ERROR")

    def test_appendix_a_precedence_grouping_declarations_and_nearest_else(self):
        source="int main(void){int x; x=1+2*3; x=(1+2)*3; if(x) if(1) x=4; else x=5; return x;}"
        _,ast,_,_=check_source(source)
        dump=ast_dump(ast)
        self.assertIn("group",dump)
        self.assertLess(dump.index("binary +"),dump.index("binary *"))
        outer=ast.kids[0].kids[0].kids[3]
        self.assertEqual(outer.k,"if")
        inner=outer.kids[1]
        self.assertEqual(inner.k,"if")
        self.assertEqual(len(inner.kids),3)  # else belongs to the closest unmatched if

    def test_syntax_recovery_reports_independent_errors_without_emitting_assembly(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"recover.cm"
            asm=Path(td)/"must_not_exist.s"
            src.write_text("int main(void) { int a = ; int b = ; return 0; }",encoding="ascii")
            script=str(ROOT/"cminorcc.py")
            checked=subprocess.run([sys.executable,script,"--check",str(src)],capture_output=True,text=True)
            self.assertEqual(checked.returncode,1)
            self.assertEqual(checked.stderr.count("error[SYNTAX_ERROR]"),2,checked.stderr)
            compiled=subprocess.run([sys.executable,script,str(src),"-o",str(asm)],capture_output=True,text=True)
            self.assertEqual(compiled.returncode,1)
            self.assertEqual(compiled.stderr.count("error[SYNTAX_ERROR]"),2,compiled.stderr)
            self.assertFalse(asm.exists())

    def test_statement_for_optional_parts_and_initializer_scope(self):
        cases=(
            "for (;1;) break;",
            "for (int i=0;;i=i+1) { if(i==1) break; }",
            "for (int i=0;i<1;) { break; }",
            "for (i=0;i<1;i=i+1) ;",
            "for (;;) break;",
        )
        for stmt in cases:
            with self.subTest(loop=stmt):
                self.assertTrue(check_source("int main(void){int i; "+stmt+" return 0;}")[3])
        with self.assertRaises(CompileError) as cm:
            check_source("int main(void){for(int i=0;i<1;i=i+1) ; return i;}")
        self.assertEqual(cm.exception.code,"NAME_ERROR")

    def test_statement_continue_targets_and_innermost_break(self):
        _,_,_,while_ir=check_source("int main(void){while(1) continue; return 0;}")
        wc=next(f for f in while_ir if f["name"]=="main")["code"]
        wtest=next(x.a for x in wc if x.op=="label")
        self.assertIn(Ins("jump",wtest),wc)
        _,_,_,for_ir=check_source("int main(void){for(;;) continue; return 0;}")
        fc=next(f for f in for_ir if f["name"]=="main")["code"]
        labels=[x.a for x in fc if x.op=="label"]
        self.assertGreaterEqual(len(labels),4)
        self.assertIn(Ins("jump",labels[2]),fc)  # continue targets for-update block
        _,_,_,nested=check_source("int main(void){while(1){for(;;){break;} break;} return 0;}")
        nc=next(f for f in nested if f["name"]=="main")["code"]
        jumps=[x.a for x in nc if x.op=="jump"]
        self.assertGreaterEqual(len(jumps),2)
        self.assertEqual(jumps[1],"L6")  # inner break exits the for loop
        self.assertEqual(jumps[-1],"L2")  # outer break exits the while loop

    def test_statement_function_returns_and_final_return_rule(self):
        _,_,_,ir=check_source("void done(void){} int main(void){done(); if(1)return 0; return 0;}")
        llvm=lower_llvm(ir)
        self.assertIn("define void @done",llvm)
        self.assertIn("ret void",llvm)
        valid="int choose(int x){if(x)return 1; return 2;} int main(void){return choose(0);}"
        self.assertTrue(check_source(valid)[3])
        invalid=(
            "int main(void){if(1)return 0;}",
            "int main(void){return 0; ;}",
        )
        for src in invalid:
            with self.subTest(src=src), self.assertRaises(CompileError) as cm:
                check_source(src)
            self.assertEqual(cm.exception.code,"RETURN_ERROR")

    def test_positive_functions_and_dump_stages(self):
        src="""int odd(int n);
int even(int n);
int even(int n) { if (n==0) return 1; return odd(n-1); }
int odd(int n) { if (n==0) return 0; return even(n-1); }
void noop(void) { return; }
int main(void) { noop(); if (even(8)) return 0; return 1; }
"""
        ts,ast,sem,ir=check_source(src)
        text=dump_ir(ir)
        self.assertIn("call even",text)
        self.assertIn("call odd",text)
        self.assertIn("call noop",text)
        llvm=lower_llvm(ir)
        self.assertIn("target triple",llvm)
        self.assertIn("sdiv i32",lower_llvm(check_source("int main(void){return 8/2;}")[3]))

    def test_ir_captures_values_before_later_side_effects(self):
        source="int pair(int a,int b){return a*10+b;} int main(void){int x=1; int z=x+(x=2); if(z!=3)return 1; x=1; if(pair(x,x=2)!=12)return 2; return 0;}"
        _,_,_,ir=check_source(source)
        text=dump_ir(ir)
        # The first read of x must occur before its assignment in each expression.
        self.assertIn("read v",text)
        self.assertIn("call pair",text)
        main_ir=next(f for f in ir if f["name"]=="main")["code"]
        stores=[i for i,x in enumerate(main_ir) if x.op=="copy" and x.a=="v2"]
        first_read=next(i for i,x in enumerate(main_ir) if x.op=="read" and x.b=="v2")
        self.assertLess(first_read,stores[1])

    def test_student_ir_has_stable_distinct_form_and_consistent_cfg(self):
        source="int add(int a,int b){return a+b;} int main(void){int x=1; int y=2; if(x<y)x=add(x,y); while(x<5){x=x+1;continue;} for(int i=0;i<2;i=i+1){if(i)break;} if(0&&(x=9)); if(1||add(x,y)); return x;}"
        _,_,_,ir=check_source(source)
        rendered=dump_ir(ir)
        self.assertEqual(rendered,dump_ir(check_source(source)[3]))
        llvm=lower_llvm(ir)
        self.assertNotEqual(rendered,llvm)
        for fn in ir:
            code=fn["code"]
            labels=[ins.a for ins in code if ins.op=="label"]
            self.assertEqual(len(labels),len(set(labels)))
            labelset=set(labels)
            for ins in code:
                if ins.op=="jump":self.assertIn(ins.a,labelset)
                if ins.op=="branch":
                    self.assertIn(ins.b,labelset)
                    self.assertIn(ins.c,labelset)
            defined=set()
            def uses(value):
                if isinstance(value,str) and value.startswith("t") and value[1:].isdigit():
                    self.assertIn(value,defined,(fn["name"],ins))
            for ins in code:
                op,a,b,c=ins.op,ins.a,ins.b,ins.c
                if op=="read":defined.add(a)
                elif op in ("neg","not","bin"): 
                    for value in (b if op=="bin" else [b]):uses(value)
                    defined.add(a)
                elif op=="copy":
                    uses(b)
                    if isinstance(a,str) and a.startswith("t"):defined.add(a)
                elif op=="call":
                    for value in c:uses(value)
                    if a is not None:defined.add(a)
                elif op in ("branch","return") and a is not None:uses(a)

    def test_llvm_assembly_is_normalized_for_gnu_as(self):
        emitted=".text"+chr(10)+".prefalign"+chr(9)+"4, .Lfunc_end0, nop"+chr(10)+".p2align 3"+chr(10)+".prefalign 3, .Lfunc_end12, nop"+chr(10)
        actual=gnu_compatible_assembly(emitted)
        self.assertEqual(actual,".text"+chr(10)+".p2align 4, 0x90"+chr(10)+".p2align 3"+chr(10)+".p2align 3, 0x90"+chr(10))
        self.assertNotIn(".prefalign",actual)

    def test_lexical_and_syntax_negative_cases(self):
        cases = [
            ("int main(void){ return 00; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 012; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 0x10; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 0b10; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 4u; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 1.0; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 2147483648; }","UNSUPPORTED_FEATURE"),
            ("#include <x>\nint main(void){return 0;}","UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
            ("%:define X 1\nint main(void){return 0;}","UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
            ("/* leading comment */ #include <x>\nint main(void){return 0;}","UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
            ("int main(void){ return 1++; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 1; /*","LEXICAL_ERROR"),
            ("int main(void){ return @; }","LEXICAL_ERROR"),
            ("int main(void){ return \"x\"; }","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 'x'; }","UNSUPPORTED_FEATURE"),
            ("int a[2]; int main(void){return 0;}","UNSUPPORTED_FEATURE"),
            ("int main(void){int a[2]; return 0;}","UNSUPPORTED_FEATURE"),
            ("int main(void){int *p; return 0;}","UNSUPPORTED_FEATURE"),
            ("float f;","UNSUPPORTED_FEATURE"),
            ("switch","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 0 }","SYNTAX_ERROR"),
            ("int main(void) { int x=; return 0; }","SYNTAX_ERROR"),
            ("int main(void) { if (1 return 0; return 0; }","SYNTAX_ERROR"),
            ("int main(void) { return 0;","SYNTAX_ERROR"),
            ("int main() { return 0; }","SYNTAX_ERROR"),
            ("int main(void) { return 0; } trailing","UNSUPPORTED_FEATURE"),
            ("int main(void){ return 0; }"+chr(92)+"\n","UNSUPPORTED_LINE_SPLICING"),
        ]
        for i,(src,want) in enumerate(cases):
            with self.subTest(case=i,expected=want):
                with self.assertRaises(CompileError) as cm:check_source(src)
                self.assertEqual(cm.exception.code,want)

    def test_semantic_negative_cases(self):
        cases=[
            ("int main(void){return x;}","NAME_ERROR"),
            ("int main(void){int x=0; int x=1; return 0;}","NAME_ERROR"),
            ("int main(void){break; return 0;}","CONTROL_FLOW_ERROR"),
            ("int main(void){continue; return 0;}","CONTROL_FLOW_ERROR"),
            ("int main(void){return;}","RETURN_ERROR"),
            ("void f(void){return 1;} int main(void){return 0;}","RETURN_ERROR"),
            ("int f(int x); int main(void){return f();} int f(int x){return x;}","CALL_ERROR"),
            ("int f(void); int main(void){return 0;}","NAME_ERROR"),
            ("int main(void){return 0;} int main(void){return 1;}","NAME_ERROR"),
            ("int main(void){return 1=2;}","TYPE_ERROR"),
            ("void f(void){return;} int main(void){return f();}","TYPE_ERROR"),
            ("int f(void) { int x=1; } int main(void){return 0;}","RETURN_ERROR"),
            ("void main(void){return;}","TYPE_ERROR"),
            ("int main(int a){return a;}","TYPE_ERROR"),
            ("int main(void){ {int x; int x;} return 0;}","NAME_ERROR"),
            ("int main(void){return f();} int f(void){return 0;}","NAME_ERROR"),
            ("int f(void){return 1;} int main(void){int f=2; f=3; return f;}",""),
            ("int f(void){return 1;} int main(void){int f=2; return f();}","TYPE_ERROR"),
            ("int f(int x); int f(void); int main(void){return 0;} int f(int x){return x;}","TYPE_ERROR"),
            ("int main(void){return 0;} int unused(void);","NAME_ERROR"),
            ("int main(void){int x=0; {int x=1; x=x+1;} return x;}",""),
            ("int main(void){return 0;} int f(int x){return x;}",""),
        ]
        for i,(src,want) in enumerate(cases):
            with self.subTest(case=i,expected=want):
                if not want:
                    check_source(src);continue
                with self.assertRaises(CompileError) as cm:check_source(src)
                self.assertEqual(cm.exception.code,want)

    def test_symbol_dump_identifies_each_lexical_scope(self):
        source="int main(void){int x=1; {int y=2;} {int z=3;} for(int i=0;i<1;i=i+1); return x;} int other(void){int q=4;return q;}"
        sem=check_source(source)[2]
        first=dump_symbols(sem)
        self.assertEqual(first,dump_symbols(sem))
        self.assertIn("s0 kind=function parent=- depth=0 function=main",first)
        self.assertIn("s1 kind=block parent=s0 depth=1 function=main",first)
        self.assertIn("s2 kind=block parent=s0 depth=1 function=main",first)
        self.assertIn("s3 kind=for parent=s0 depth=1 function=main",first)
        self.assertIn("s4 kind=function parent=- depth=0 function=other",first)
        self.assertIn("local y scope=s1 depth=1",first)
        self.assertIn("local z scope=s2 depth=1",first)

    def test_output_write_failures_report_io_error_and_preserve_destination(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"sample.cm";dest=Path(td)/"out.s"
            src.write_text("int main(void){return 0;}",encoding="ascii")
            for failure in ("mkstemp","replace"):
                with self.subTest(failure=failure):
                    dest.write_text("old assembly",encoding="ascii")
                    def fake_llc(args,**kwargs):
                        generated=Path(args[args.index("-o")+1])
                        generated.write_text("new assembly",encoding="ascii")
                        return subprocess.CompletedProcess(args,0,"","")
                    stderr=io.StringIO()
                    with patch.object(cminorcc,"find_llc",return_value="llc-test"), patch.object(cminorcc.subprocess,"run",side_effect=fake_llc), patch.object(cminorcc.tempfile,"mkstemp",side_effect=PermissionError("output directory is not writable")) if failure=="mkstemp" else patch.object(cminorcc.os,"replace",side_effect=PermissionError("destination replacement denied")), redirect_stderr(stderr):
                        status=cminorcc.main([str(src),"-o",str(dest)])
                    self.assertEqual(status,1)
                    self.assertIn("error[IO_ERROR]",stderr.getvalue())
                    self.assertEqual(dest.read_text(encoding="ascii"),"old assembly")
                    self.assertEqual(list(Path(td).glob("out.s.*.tmp")),[])

    def test_backend_process_failure_reports_command_status_and_preserves_destination(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"sample.cm";dest=Path(td)/"out.s"
            src.write_text("int main(void){return 0;}",encoding="ascii")
            dest.write_text("old assembly",encoding="ascii")
            stderr=io.StringIO()
            with patch.object(cminorcc,"find_llc",return_value="llc-test"), patch.object(cminorcc.subprocess,"run",return_value=subprocess.CompletedProcess(["llc-test"],7,"","invalid LLVM IR")), redirect_stderr(stderr):
                status=cminorcc.main([str(src),"-o",str(dest)])
            self.assertEqual(status,1)
            self.assertIn("error[BACKEND_ERROR]",stderr.getvalue())
            self.assertIn("llc-test",stderr.getvalue())
            self.assertIn("exited 7",stderr.getvalue())
            self.assertEqual(dest.read_text(encoding="ascii"),"old assembly")

    def test_representative_srs_programs(self):
        for filename in ("factorial.cm","loops.cm","void_call.cm"):
            with self.subTest(filename=filename):
                ts,ast,sem,ir=compile_source(str(ROOT/"examples"/filename))
                self.assertTrue(ir)

    def test_srs_minimum_boundaries(self):
        params=list("abcdef")
        sumfn="int sum("+",".join("int "+p for p in params)+"){return "+"+".join(params)+";}"
        self.assertTrue(check_source(sumfn+" int main(void){if(sum(1,2,3,4,5,6)!=21)return 1;return 0;}")[3])
        with self.assertRaises(CompileError) as cm:check_source("int f(int a,int b,int c,int d,int e,int f,int g){return g;} int main(void){return 0;}")
        self.assertEqual(cm.exception.code,"UNSUPPORTED_FEATURE")
        helpers="".join(f"int f{i}(void){{return {i%10};}}" for i in range(31))
        self.assertTrue(check_source(helpers+" int main(void){return f30();}")[3])
        too_many="".join(f"int f{i}(void){{return {i%10};}}" for i in range(32))+"int main(void){return 0;}"
        with self.assertRaises(CompileError) as cm:check_source(too_many)
        self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        locals_src="".join(f"int local{i}={i%10};" for i in range(64))
        self.assertTrue(check_source("int main(void){"+locals_src+"return 0;}")[3])
        too_many_locals="".join(f"int local{i}={i%10};" for i in range(65))
        with self.assertRaises(CompileError) as cm:check_source("int main(void){"+too_many_locals+"return 0;}")
        self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        blocks="{"*15+";"+"}"*15
        self.assertTrue(check_source("int main(void){"+blocks+"return 0;}")[3])
        with self.assertRaises(CompileError) as cm:check_source("int main(void){"+"{"*16+";"+"}"*16+"return 0;}")
        self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        nested="("*16+"1"+")"*16
        self.assertTrue(check_source("int main(void){return "+nested+";}")[3])
        with self.assertRaises(CompileError) as cm:check_source("int main(void){return "+"("*17+"1"+")"*17+";}")
        self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        prefix="int main(void){return 0;}\n"
        remaining=32768-len(prefix.encode("ascii"));chunks=[]
        while remaining>1002:
            chunks.append("//"+"x"*1000+"\n");remaining-=1003
        if remaining:chunks.append("//"+"x"*(remaining-2))
        large=prefix+"".join(chunks)
        self.assertEqual(len(large.encode("ascii")),32768)
        with tempfile.TemporaryDirectory() as td:
            large_path=Path(td)/"large.cm";large_path.write_bytes(large.encode("ascii"))
            self.assertTrue(compile_source(str(large_path))[3])
            large_path.write_bytes((large+" ").encode("ascii"))
            with self.assertRaises(CompileError) as cm:compile_source(str(large_path))
            self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        one_line="int main(void){return 0;}"
        line=one_line+"//"+"x"*(2048-len(one_line)-2)
        self.assertEqual(len(line),2048)
        self.assertTrue(check_source(line)[3])
        with tempfile.TemporaryDirectory() as td:
            long_path=Path(td)/"long.cm";long_path.write_text(line+"x",encoding="ascii")
            with self.assertRaises(CompileError) as cm:compile_source(str(long_path))
            self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        repeated_items="\n".join("x;"*n for n in (500,500,500,491))
        tokens="int main(void){int x=0;+x;"+repeated_items+"return x;}"
        with tempfile.TemporaryDirectory() as td:
            token_path=Path(td)/"tokens.cm";token_path.write_text(tokens,encoding="ascii")
            self.assertEqual(len(compile_source(str(token_path))[0])-1,4000)
            token_path.write_text(tokens+"x;",encoding="ascii")
            with self.assertRaises(CompileError) as cm:compile_source(str(token_path))
            self.assertEqual(cm.exception.code,"LIMIT_ERROR")
        repeated_flat="x=x+1;"*660+"x=x;"*4+"x;"*2+"while(0);"
        repeated="\n".join(repeated_flat[i:i+900] for i in range(0,len(repeated_flat),900))
        token_source="int main(void){int x=0;"+repeated+"return x;}"
        self.assertTrue(check_source(token_source)[3])

    def test_cli_dumps_and_options(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"sample.cm"
            src.write_text("int main(void){int x=1; return x;}",encoding="ascii")
            script=str(ROOT/"cminorcc.py")
            for flag,fragment in (("--version","cminorcc"),("--capabilities","LLVM llc"),("--help","usage: cminorcc")):
                result=subprocess.run([sys.executable,script,flag],capture_output=True,text=True)
                with self.subTest(flag=flag):
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertIn(fragment,result.stdout)
            for flag,fragment in (("--dump-tokens","INT"),("--dump-ast","program"),("--dump-symbols","local x"),("--dump-ir","function int main"),("--emit-backend-ir","define i32 @main")):
                result=subprocess.run([sys.executable,script,flag,str(src)],capture_output=True,text=True)
                with self.subTest(flag=flag):
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertIn(fragment,result.stdout)
                    again=subprocess.run([sys.executable,script,flag,str(src)],capture_output=True,text=True)
                    self.assertEqual(result.stdout,again.stdout)
                    self.assertEqual(result.stderr,again.stderr)
            result=subprocess.run([sys.executable,script,"--check",str(src)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertFalse(src.with_suffix(".s").exists())
            result=subprocess.run([sys.executable,script,"--dump-ir","--dump-ast",str(src)],capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            env=dict(os.environ);env["PATH"]=""
            result=subprocess.run([sys.executable,script,str(src),"-o",str(Path(td)/"out.s")],capture_output=True,text=True,env=env)
            self.assertNotEqual(result.returncode,0)
            self.assertIn("BACKEND_ERROR",result.stderr)

    def test_cli_command_errors_capabilities_and_output_routing(self):
        script=str(ROOT/"cminorcc.py")
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"sample.cm";src.write_text("int main(void){return 0;}",encoding="ascii")
            backend_il=Path(td)/"sample.ll"
            for args in ([],["--unknown",str(src)],[str(src),str(src)],["--backend=qbe",str(src)]):
                result=subprocess.run([sys.executable,script,*args],capture_output=True,text=True)
                with self.subTest(args=args):
                    self.assertEqual(result.returncode,2)
                    self.assertEqual(result.stdout,"")
                    self.assertIn("COMMAND_ERROR",result.stderr)
            missing=subprocess.run([sys.executable,script,str(Path(td)/"absent.cm")],capture_output=True,text=True)
            self.assertEqual(missing.returncode,1)
            self.assertIn("IO_ERROR",missing.stderr)
            self.assertIn("absent.cm",missing.stderr)
            cap=subprocess.run([sys.executable,script,"--capabilities"],capture_output=True,text=True)
            self.assertEqual(cap.returncode,0,cap.stderr)
            for fragment in ("C Minor 1.0.0","Linux x86-64","LLVM llc",".cm or .c","32 KiB","4000 tokens","Preprocessing: disabled","Optional extensions: none"):
                self.assertIn(fragment,cap.stdout)
            emitted=subprocess.run([sys.executable,script,"--emit-backend-ir",str(src),"-o",str(backend_il)],capture_output=True,text=True)
            self.assertEqual(emitted.returncode,0,emitted.stderr)
            self.assertIn("define i32 @main",backend_il.read_text(encoding="utf-8"))

    def test_backend_failure_preserves_existing_assembly(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"sample.cm";dest=Path(td)/"out.s"
            src.write_text("int main(void){return 0;}",encoding="ascii")
            dest.write_text("old assembly",encoding="ascii")
            env=dict(os.environ);env["PATH"]=""
            result=subprocess.run([sys.executable,str(ROOT/"cminorcc.py"),str(src),"-o",str(dest)],capture_output=True,text=True,env=env)
            self.assertEqual(result.returncode,1)
            self.assertEqual(dest.read_text(encoding="ascii"),"old assembly")

    def test_source_diagnostics_include_code_and_location(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/"bad.cm";src.write_text("int main(void) {\n return missing;\n}",encoding="ascii")
            result=subprocess.run([sys.executable,str(ROOT/"cminorcc.py"),"--check",str(src)],capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            self.assertIn("NAME_ERROR",result.stderr)
            self.assertIn(str(src),result.stderr)
            self.assertIn("error[NAME_ERROR]",result.stderr)
            self.assertIn(":2:",result.stderr)

    def test_error_examples_fail_with_located_diagnostics_before_assembly(self):
        examples=(
            ("lexical_error.cm","LEXICAL_ERROR"),
            ("syntax_error.cm","SYNTAX_ERROR"),
            ("semantic_error.cm","NAME_ERROR"),
        )
        with tempfile.TemporaryDirectory() as td:
            for name,code in examples:
                with self.subTest(example=name):
                    src=Path(td)/name
                    src.write_text((ROOT/"examples"/"errors"/name).read_text(encoding="ascii"),encoding="ascii")
                    result=subprocess.run([sys.executable,str(ROOT/"cminorcc.py"),str(src)],capture_output=True,text=True)
                    self.assertEqual(result.returncode,1,result.stderr)
                    self.assertIn(f"error[{code}]",result.stderr)
                    self.assertIn(str(src)+":1:",result.stderr)
                    self.assertFalse(src.with_suffix(".s").exists())

    def test_one_hundred_distinct_malformed_inputs_are_bounded(self):
        with tempfile.TemporaryDirectory() as td:
            for i in range(1,101):
                src=Path(td)/f"mutated_{i}.cm"
                src.write_text(f"int main(void){{ int x = {' '*i}@0; return 0; }}",encoding="ascii")
                start=time.monotonic()
                result=subprocess.run([sys.executable,str(ROOT/"cminorcc.py"),"--check",str(src)],capture_output=True,text=True,timeout=5)
                self.assertEqual(result.returncode,1,f"mutation {i}: {result.stdout} {result.stderr}")
                self.assertLess(time.monotonic()-start,5.0)

if __name__=="__main__":unittest.main()
