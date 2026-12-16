"""Linux end-to-end checks using only student output plus system toolchain tools."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LLVM = shutil.which("llc-23") or shutil.which("llc")
GCC = shutil.which("gcc")

NATIVE_CASES = [
    ("precedence", "int main(void){if(2+3*4!=14)return 1;return 0;}"),
    ("grouping", "int main(void){if((2+3)*4!=20)return 1;return 0;}"),
    ("left_associative", "int main(void){if(10-3-2!=5)return 1;return 0;}"),
    ("right_assignment", "int main(void){int a=0;int b=0;a=b=7;if(a!=7||b!=7)return 1;return 0;}"),
    ("unary_and_bool", "int main(void){if(+3!=3||-3!=-3||!0!=1||!1!=0)return 1;return 0;}"),
    ("signed_division_remainder", "int main(void){if(-7/3!=-2||-7%3!=-1||7/-3!=-2||7%-3!=1)return 1;return 0;}"),
    ("comparison_normalization", "int main(void){if((2<3)!=1||(2>3)!=0||(3==3)!=1||(3!=3)!=0)return 1;return 0;}"),
    ("binary_left_to_right", "int main(void){int x=1;int y=x+(x=2);if(y!=3||x!=2)return 1;return 0;}"),
    ("assignment_rhs_first", "int main(void){int a=0;int b=0;a=(b=9);if(a!=9||b!=9)return 1;return 0;}"),
    ("call_args_left_to_right", "int pair(int a,int b){return a*10+b;} int main(void){int x=1;if(pair(x,x=2)!=12)return 1;return 0;}"),
    ("forward_prototype", "int add(int a,int b); int main(void){if(add(19,23)!=42)return 1;return 0;} int add(int a,int b){return a+b;}"),
    ("mutual_recursion", "int even(int n);int odd(int n);int even(int n){if(n==0)return 1;return odd(n-1);}int odd(int n){if(n==0)return 0;return even(n-1);}int main(void){if(!even(8)||odd(8))return 1;return 0;}"),
    ("void_fallthrough", "void noop(void){} int main(void){noop();return 0;}"),
    ("void_return", "void done(void){return;} int main(void){done();return 0;}"),
    ("shadowing", "int main(void){int x=4;{int x=9;if(x!=9)return 1;}if(x!=4)return 1;return 0;}"),
    ("while_continue_break", "int main(void){int i=0;int s=0;while(i<9){i=i+1;if(i==3)continue;if(i==7)break;s=s+i;}if(s!=18||i!=7)return 1;return 0;}"),
    ("for_continue_update", "int main(void){int s=0;for(int i=0;i<6;i=i+1){if(i==2)continue;s=s+i;}if(s!=13)return 1;return 0;}"),
    ("for_omitted_clauses", "int main(void){int i=0;for(;;){i=i+1;if(i==4)break;}if(i!=4)return 1;return 0;}"),
    ("short_circuit", "int main(void){int x=0;if(0&&(x=1));if(1||(x=2));if(x!=0)return 1;return 0;}"),
    ("early_return", "int choose(int x){if(x)return 7;return 9;} int main(void){if(choose(1)!=7||choose(0)!=9)return 1;return 0;}"),
    ("six_parameters", "int sum(int a,int b,int c,int d,int e,int f){return a+b+c+d+e+f;} int main(void){if(sum(1,2,3,4,5,6)!=21)return 1;return 0;}"),
    ("nested_calls", "int inc(int x){return x+1;} int twice(int x){return x*2;} int main(void){if(twice(inc(4))!=10)return 1;return 0;}"),
    ("empty_and_expression_statements", "int main(void){int x=0;;x=x+1;x;if(x!=1)return 1;return 0;}"),
    ("for_expression_initializer", "int main(void){int s=0;for(s=1;s<4;s=s+1)s=s;if(s!=4)return 1;return 0;}"),
    ("logical_normalization", "int main(void){if((2&&9)!=1||(0||7)!=1||(0&&7)!=0||(4||0)!=1)return 1;return 0;}"),
]


@unittest.skipUnless(LLVM and GCC and sys.platform.startswith("linux"),
                     "native acceptance matrix requires Linux, LLVM llc, and GCC")
class NativeAcceptance(unittest.TestCase):
    def test_student_pipeline_assembles_links_and_matches_expected_status(self):
        with tempfile.TemporaryDirectory(prefix="cminor-native-") as td:
            work = Path(td)
            cases = [(name, source) for name, source in NATIVE_CASES]
            cases += [(p.stem, p.read_text(encoding="ascii"))
                      for p in sorted((ROOT / "examples").glob("*.cm"))]
            for name, source in cases:
                with self.subTest(program=name):
                    src = work / f"{name}.cm"
                    asm = work / f"{name}.s"
                    obj = work / f"{name}.o"
                    exe = work / name
                    src.write_text(source, encoding="ascii")
                    commands = [
                        [str(ROOT / "cminorcc"), str(src), "-o", str(asm)],
                        [GCC, "-c", str(asm), "-o", str(obj)],
                        [GCC, "-no-pie", str(obj), "-o", str(exe)],
                    ]
                    for command in commands:
                        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
                        self.assertEqual(result.returncode, 0,
                                         f"command {command!r} failed ({result.returncode}): {result.stderr}")
                    result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0,
                                     f"{name} expected exit status 0, got {result.returncode}; stderr={result.stderr}")


if __name__ == "__main__":
    unittest.main()
