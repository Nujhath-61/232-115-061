#!/usr/bin/env python3
"""C Minor compiler with handwritten lexer/parser, semantic analysis, student IR, LLVM lowering."""
import argparse, json, os, shutil, subprocess, sys, tempfile
import re
from dataclasses import dataclass, field
from pathlib import Path

VERSION="1.0.0"
KEYWORDS={"int","void","if","else","while","for","break","continue","return"}
C_RESERVED={"char","bool","_Bool","true","false","unsigned","signed","short","long","float","double","struct","union","enum","typedef","const","volatile","static","extern","auto","register","restrict","_Atomic","_Complex","_Imaginary","inline","goto","switch","case","default","do","sizeof","_Alignas","_Alignof","_Generic","_Noreturn","_Static_assert","_Thread_local","typeof","typeof_unqual","nullptr","constexpr","alignas","alignof","static_assert","thread_local","_BitInt","_Decimal","_Decimal32","_Decimal64","_Decimal128"}
OPS=("<<=",">>=","++","--","+=","-=","*=","/=","%=","<<",">>","<=",">=","==","!=","&&","||","&=","|=","^=","->","...", "<",">","+","-","*","/","%","!","=","&","|","^","?","~")
PUNCT=set("(){};,")

@dataclass
class Token:
    kind:str; value:str; file:str; line:int; col:int; endline:int; endcol:int
    def loc(self): return f"{self.file}:{self.line}:{self.col}"

class CompileError(Exception):
    def __init__(self,code,msg,tok=None,diagnostics=None):
        self.code,self.msg,self.tok=code,msg,tok
        self.diagnostics=diagnostics or [(code,msg,tok)]
def error(code,msg,tok=None): raise CompileError(code,msg,tok)

class Lexer:
    def __init__(self,s,file): self.s=s; self.file=file; self.i=0; self.line=1; self.col=1; self.line_prefix=True; self.ts=[]
    def peek(self,n=0): return self.s[self.i+n] if self.i+n<len(self.s) else ""
    def take(self):
        c=self.peek()
        if not c:return ""
        self.i+=1
        if c=="\r" and self.peek()=="\n": self.i+=1; self.line+=1; self.col=1; self.line_prefix=True; return "\n"
        if c=="\n": self.line+=1; self.col=1; self.line_prefix=True
        else:
            self.col+=1
            if c not in " \t\v\f": self.line_prefix=False
        return c
    def add(self,k,v,l,c): self.ts.append(Token(k,v,self.file,l,c,self.line,self.col))
    def scan(self):
        while self.peek():
            c=self.peek()
            if c=="\r" and self.peek(1)!="\n":error("LEXICAL_ERROR","standalone carriage returns are unsupported",Token("",c,self.file,self.line,self.col,self.line,self.col+1))
            if c in " \t\v\f\r\n": self.take(); continue
            if c=="\\" and (self.peek(1)=="\n" or self.peek(1)=="\r" and self.peek(2)=="\n"):
                error("UNSUPPORTED_LINE_SPLICING","line splicing is outside C Minor",Token("",c,self.file,self.line,self.col,self.line,self.col+1))
            if c=="/" and self.peek(1)=="/":
                while self.peek() and self.peek() not in "\r\n": self.take()
                continue
            if c=="/" and self.peek(1)=="*":
                l,co=self.line,self.col; prefix=self.line_prefix; self.take(); self.take()
                while self.peek() and not(self.peek()=="*" and self.peek(1)=="/"): self.take()
                if not self.peek(): error("LEXICAL_ERROR","unterminated block comment",Token("","/*",self.file,l,co,l,co+2))
                self.take(); self.take()
                if self.line>l or prefix:self.line_prefix=True
                continue
            if c=="#" or self.s.startswith("%:",self.i):
                if self.line_prefix: error("UNSUPPORTED_PREPROCESSING_DIRECTIVE","preprocessing directives are disabled",Token("",c,self.file,self.line,self.col,self.line,self.col+1))
                error("LEXICAL_ERROR",f"unexpected character {c!r}",Token("",c,self.file,self.line,self.col,self.line,self.col+1))
            l,co=self.line,self.col
            if ord(c)>127: error("LEXICAL_ERROR","non-ASCII source characters are unsupported",Token("",c,self.file,l,co,l,co+1))
            if c in "\"'": error("UNSUPPORTED_FEATURE","string and character literals are outside C Minor",Token("",c,self.file,l,co,l,co+1))
            if c.isdigit():
                v=""
                while self.peek().isascii() and self.peek().isdigit(): v+=self.take()
                if self.peek() and (self.peek().isascii() and (self.peek().isalnum() or self.peek() in "_.") ):
                    while self.peek() and self.peek().isascii() and (self.peek().isalnum() or self.peek() in "_."): v+=self.take()
                    error("UNSUPPORTED_FEATURE",f"unsupported integer literal {v!r}",Token("",v,self.file,l,co,self.line,self.col))
                if len(v)>1 and v[0]=="0": error("UNSUPPORTED_FEATURE",f"leading-zero literal {v!r} is unsupported",Token("",v,self.file,l,co,self.line,self.col))
                if int(v)>2147483647:error("UNSUPPORTED_FEATURE","integer literal exceeds 2147483647",Token("",v,self.file,l,co,self.line,self.col))
                self.add("INT",v,l,co); continue
            if c.isascii() and (c.isalpha() or c=="_"):
                v=""
                while self.peek().isascii() and (self.peek().isalnum() or self.peek()=="_"):v+=self.take()
                if v in C_RESERVED:error("UNSUPPORTED_FEATURE",f"reserved C keyword {v!r} is outside C Minor",Token("",v,self.file,l,co,self.line,self.col))
                self.add(v.upper() if v in KEYWORDS else "ID",v,l,co);continue
            if c in "[]":
                self.take();error("UNSUPPORTED_FEATURE","arrays are outside C Minor",Token("OP",c,self.file,l,co,self.line,self.col))
            if c in PUNCT:self.take();self.add(c,c,l,co);continue
            op=next((x for x in OPS if self.s.startswith(x,self.i)),None)
            if op:
                for _ in op:self.take()
                tok=Token("OP",op,self.file,l,co,self.line,self.col)
                if op not in {"<",">","+","-","*","/","%","!","=","<=",">=","==","!=","&&","||"}:error("UNSUPPORTED_FEATURE",f"operator {op!r} is outside C Minor",tok)
                self.ts.append(tok);continue
            self.take();error("LEXICAL_ERROR",f"unexpected character {c!r}",Token("",c,self.file,l,co,self.line,self.col))
        self.ts.append(Token("EOF","",self.file,self.line,self.col,self.line,self.col));return self.ts

@dataclass
class Node:
    k:str; t:Token; v:object=None; kids:list=field(default_factory=list); end:Token=None; info:dict=field(default_factory=dict)
    def span(self):
        e=self.end or self.t;return f"{self.t.line}:{self.t.col}-{e.endline}:{e.endcol}"

class Parser:
    PREC={"=":1,"||":2,"&&":3,"==":4,"!=":4,"<":5,"<=":5,">":5,">=":5,"+":6,"-":6,"*":7,"/":7,"%":7}
    def __init__(self,ts):self.ts=ts;self.i=0;self.errors=[];self.expr_depth=0;self.block_depth=0
    def p(self):return self.ts[self.i]
    def eat(self,v=None,k=None):
        t=self.p()
        if v is not None and t.value!=v or k is not None and t.kind!=k:return None
        self.i+=1;return t
    def need(self,v=None,k=None):
        t=self.eat(v,k)
        if not t:error("SYNTAX_ERROR",f"expected {v if v is not None else k}, found {self.p().value or 'end of file'}",self.p())
        return t
    def ident(self):return self.need(k="ID")
    def parse(self):
        fs=[]
        while self.p().kind!="EOF":
            before=self.i
            try:
                rt=self.eat("int") or self.eat("void")
                if not rt:error("UNSUPPORTED_FEATURE","only function declarations and definitions are allowed at file scope",self.p())
                if self.p().value=="*":error("UNSUPPORTED_FEATURE","pointer declarations are outside C Minor",self.p())
                name=self.ident()
                if self.p().value!="(":error("UNSUPPORTED_FEATURE","global objects are outside C Minor; expected a function declaration",self.p())
                self.need("(");params=[];voidmarker=False
                if self.eat("void"):voidmarker=True
                elif self.p().value!=")":
                    while True:
                        typ=self.need("int");pt=self.eat(k="ID");params.append(Node("param",pt or typ,pt.value if pt else None,end=pt or typ))
                        if not self.eat(","):break
                else:error("SYNTAX_ERROR","use (void) to declare a function with no parameters",self.p())
                self.need(")")
                if len(params)>6:error("UNSUPPORTED_FEATURE","functions may have at most six parameters",name)
                definition=self.p().value=="{"
                if definition:
                    if not voidmarker and any(p.v is None for p in params):error("SYNTAX_ERROR","definition parameters require names",name)
                    b=self.block();fs.append(Node("function",rt,{"name":name.value,"name_token":name,"ret":rt.value,"params":params,"definition":True,"void":voidmarker},[b],b.end))
                    if len({f.v["name"] for f in fs})>32:error("LIMIT_ERROR","source exceeds 32 user-defined functions",name)
                    if sum(1 for f in fs if f.v["definition"])>32:error("LIMIT_ERROR","source exceeds 32 function definitions",name)
                else:
                    e=self.need(";");fs.append(Node("function",rt,{"name":name.value,"name_token":name,"ret":rt.value,"params":params,"definition":False,"void":voidmarker},[],e))
            except CompileError as e:
                if e.code!="SYNTAX_ERROR":raise
                self.errors.extend(e.diagnostics)
                self.recover_external()
                if self.i==before and self.p().kind!="EOF":self.i+=1
        anchor=fs[0].t if fs else self.p()
        end=fs[-1].end if fs else self.p()
        if self.errors:
            first=self.errors[0]
            raise CompileError("SYNTAX_ERROR",first[1],first[2],self.errors)
        return Node("program",anchor,None,fs,end)
    def recover_external(self):
        depth=0
        while self.p().kind!="EOF":
            t=self.p()
            if t.value=="{" : depth+=1
            elif t.value=="}":
                if depth==0:self.i+=1;return
                depth-=1
                if depth==0:self.i+=1;return
            elif t.value==";" and depth==0:self.i+=1;return
            self.i+=1
    def recover_block_item(self):
        depth=0
        while self.p().kind!="EOF":
            t=self.p()
            if t.value=="{" : depth+=1
            elif t.value=="}":
                if depth==0:return
                depth-=1
            elif t.value==";" and depth==0:self.i+=1;return
            self.i+=1
    def block(self):
        self.block_depth+=1
        if self.block_depth>16:
            self.block_depth-=1
            error("LIMIT_ERROR","block nesting exceeds 16 levels",self.p())
        try:
            s=self.need("{");items=[]
            while self.p().value!="}":
                if self.p().kind=="EOF":error("SYNTAX_ERROR","unterminated block",s)
                before=self.i
                try:items.append(self.decl() if self.p().value=="int" else self.stmt())
                except CompileError as e:
                    if e.code!="SYNTAX_ERROR":raise
                    self.errors.extend(e.diagnostics)
                    self.recover_block_item()
                    if self.i==before and self.p().value!="}":self.i+=1
            e=self.need("}")
            if sum(1 for item in items if item.k=="decl")>64:error("LIMIT_ERROR","block exceeds 64 local declarations",items[64].t)
            return Node("block",s,None,items,e)
        finally:self.block_depth-=1
    def decl(self):
        t=self.need("int")
        if self.p().value=="*":error("UNSUPPORTED_FEATURE","pointer declarations are outside C Minor",self.p())
        n=self.ident();init=[]
        if self.p().value=="[":error("UNSUPPORTED_FEATURE","array declarations are outside C Minor",self.p())
        if self.eat("="):init=[self.expr()]
        e=self.need(";");return Node("decl",t,n.value,init,e)
    def stmt(self):
        t=self.p()
        if t.value=="{":return self.block()
        if self.eat(";"):return Node("empty",t,end=t)
        if self.eat("if"):
            self.need("(");c=self.expr();self.need(")");a=self.stmt();kids=[c,a]
            if self.eat("else"):kids.append(self.stmt())
            return Node("if",t,None,kids,kids[-1].end)
        if self.eat("while"):
            self.need("(");c=self.expr();self.need(")");b=self.stmt();return Node("while",t,None,[c,b],b.end)
        if self.eat("for"):
            self.need("(")
            if self.p().value=="int":init=self.decl()
            else:
                x=None if self.p().value==";" else self.expr();e=self.need(";");init=Node("forinit",t,None,[x] if x else [],e)
            cond=None if self.p().value==";" else self.expr();self.need(";")
            upd=None if self.p().value==")" else self.expr();self.need(")");b=self.stmt()
            return Node("for",t,None,[init,cond,upd,b],b.end)
        if self.eat("break"):e=self.need(";");return Node("break",t,end=e)
        if self.eat("continue"):e=self.need(";");return Node("continue",t,end=e)
        if self.eat("return"):
            x=None if self.p().value==";" else self.expr();e=self.need(";");return Node("return",t,None,[x] if x else [],e)
        x=None if self.p().value==";" else self.expr();e=self.need(";");return Node("exprstmt",t,None,[x] if x else [],e)
    def expr(self,minp=1):
        self.expr_depth+=1
        if self.expr_depth>17:
            self.expr_depth-=1
            error("LIMIT_ERROR","expression nesting exceeds 16 levels",self.p())
        try:return self._expr(minp)
        finally:self.expr_depth-=1
    def _expr(self,minp=1):
        t=self.p()
        if t.value in ("+","-","!"):self.i+=1;left=Node("unary",t,t.value,[self.expr(8)],self.ts[self.i-1])
        elif t.kind=="INT":self.i+=1;left=Node("int",t,int(t.value),end=t)
        elif t.kind=="ID":
            self.i+=1
            if self.eat("("):
                args=[]
                if self.p().value!=")":
                    while True:
                        args.append(self.expr())
                        if not self.eat(","):break
                e=self.need(")");left=Node("call",t,t.value,args,e)
            else:left=Node("id",t,t.value,end=t)
        elif self.eat("("):
            left0=self.expr();e=self.need(")");left=Node("group",t,None,[left0],e)
        else:error("SYNTAX_ERROR","expected expression",t)
        while self.p().value in self.PREC and self.PREC[self.p().value]>=minp:
            op=self.p();self.i+=1;prec=self.PREC[op.value];right=self.expr(prec if op.value=="=" else prec+1)
            left=Node("assign" if op.value=="=" else "binary",op,op.value,[left,right],right.end)
        return left

def ast_dump(n,d=0):
    x="  "*d
    if n is None:return f"{x}omitted"
    if n.k=="function":
        z=n.v;extra=f" {z['ret']} {z['name']}({', '.join('int '+str(p.v or '_') for p in z['params']) or ('void' if z['void'] else '')}) {'definition' if z['definition'] else 'prototype'}"
    else:extra=(" "+str(n.v)) if n.v is not None else ""
    return "\n".join([f"{x}{n.k}{extra} [{n.span()}]"]+[ast_dump(k,d+1) for k in n.kids])

class Semantics:
    def __init__(self,p):self.p=p;self.funcs={};self.symbols=[];self.refs=[];self.scope_records=[];self.nid=0;self.next_scope=0
    def run(self):
        for f in self.p.kids:
            d=f.v;sig=(d["ret"],len(d["params"]));old=self.funcs.get(d["name"])
            if old and old["sig"]!=sig:error("TYPE_ERROR",f"incompatible declaration of {d['name']}",f.t)
            if not old:self.funcs[d["name"]]={"sig":sig,"defs":0,"tok":d["name_token"]}
            if d["definition"]:
                self.funcs[d["name"]]["defs"]+=1
                if self.funcs[d["name"]]["defs"]>1:error("NAME_ERROR",f"multiple definitions of {d['name']}",f.t)
        if self.funcs.get("main",{}).get("sig")!=("int",0):error("TYPE_ERROR","program requires exactly int main(void)",self.p.t)
        for name,x in self.funcs.items():
            if x["defs"]!=1:error("NAME_ERROR",f"function {name} is declared but has no definition",x["tok"])
        prior=set()
        for f in self.p.kids:
            if f.v["definition"]:
                self.visible=prior|{f.v["name"]};self.scopes=[];self.scope_ids=[];self.loops=0;self.ret=f.v["ret"]
                self.push_scope("function",f.v["name"])
                for p in f.v["params"]:p.info["sym"]=self.declare(p.v,p.t,"parameter")
                self.block(f.kids[0],False)
                if self.ret=="int" and (not f.kids[0].kids or f.kids[0].kids[-1].k!="return" or not f.kids[0].kids[-1].kids):
                    error("RETURN_ERROR","int function must end with a top-level return expression",f.kids[0].end)
                self.pop_scope()
            prior.add(f.v["name"])
        return self
    def declare(self,name,t,kind):
        if name in self.scopes[-1]:error("NAME_ERROR",f"duplicate declaration of {name} in this scope",t)
        sym={"name":name,"id":f"v{self.nid}","kind":kind,"scope":self.scope_ids[-1],"depth":len(self.scopes)-1,"line":t.line,"col":t.col};self.nid+=1
        self.scopes[-1][name]=sym;self.symbols.append(sym);return sym
    def push_scope(self,kind,function=None):
        sid=f"s{self.next_scope}";self.next_scope+=1
        parent=self.scope_ids[-1] if self.scope_ids else None
        depth=len(self.scopes)
        self.scope_ids.append(sid);self.scopes.append({})
        owner=function if function is not None else (self.scope_records[-1]["function"] if self.scope_records else "?")
        self.scope_records.append({"id":sid,"parent":parent,"depth":depth,"kind":kind,"function":owner})
    def pop_scope(self):
        self.scopes.pop();self.scope_ids.pop()
    def lookup(self,n):
        for scope in reversed(self.scopes):
            if n.v in scope:
                n.info["sym"]=scope[n.v];self.refs.append((n,"variable",scope[n.v]["id"]));return scope[n.v]
        error("NAME_ERROR",f"undeclared identifier {n.v}",n.t)
    def local_symbol(self,name):
        for scope in reversed(self.scopes):
            if name in scope:return scope[name]
        return None
    def block(self,n,new=True):
        if new:self.push_scope("block")
        for s in n.kids:
            if s.k=="decl":
                s.info["sym"]=self.declare(s.v,s.t,"local")
                if s.kids:self.as_int(s.kids[0])
            else:self.stmt(s)
        if new:self.pop_scope()
    def stmt(self,n):
        if n.k=="block":self.block(n);return
        if n.k=="decl":return
        if n.k=="exprstmt":
            if n.kids:self.expr(n.kids[0])
            return
        if n.k=="if":self.as_int(n.kids[0]);self.stmt(n.kids[1]);self.stmt(n.kids[2]) if len(n.kids)>2 else None;return
        if n.k=="while":self.as_int(n.kids[0]);self.loops+=1;self.stmt(n.kids[1]);self.loops-=1;return
        if n.k=="for":
            self.push_scope("for");init,cond,upd,b=n.kids
            if init.k=="decl":init.info["sym"]=self.declare(init.v,init.t,"local");self.as_int(init.kids[0]) if init.kids else None
            elif init.kids:self.as_int(init.kids[0])
            if cond:self.as_int(cond)
            if upd:self.as_int(upd)
            self.loops+=1;self.stmt(b);self.loops-=1;self.pop_scope();return
        if n.k in ("break","continue"):
            if not self.loops:error("CONTROL_FLOW_ERROR",f"{n.k} used outside a loop",n.t)
            return
        if n.k=="return":
            has=bool(n.kids)
            if (self.ret=="int")!=has:error("RETURN_ERROR",f"invalid return form in {self.ret} function",n.t)
            if has:self.as_int(n.kids[0])
    def as_int(self,n):
        info=self.expr(n)
        if info["type"]!="int":error("TYPE_ERROR","void expression cannot be used as a value",n.t)
        return info
    def expr(self,n):
        if n.k=="group":n.info=self.expr(n.kids[0]);return n.info
        if n.k=="int":n.info={"type":"int","lv":False};return n.info
        if n.k=="id":self.lookup(n);n.info.update(type="int",lv=True);return n.info
        if n.k=="call":
            if self.local_symbol(n.v):error("TYPE_ERROR",f"{n.v} names a local variable, not a function",n.t)
            if n.v not in self.visible:error("NAME_ERROR",f"function {n.v} must be declared before use",n.t)
            self.refs.append((n,"function",n.v))
            ret,argc=self.funcs[n.v]["sig"]
            if len(n.kids)!=argc:error("CALL_ERROR",f"{n.v} expects {argc} arguments, got {len(n.kids)}",n.t)
            for x in n.kids:self.as_int(x)
            n.info={"type":ret,"lv":False};return n.info
        if n.k=="unary":self.as_int(n.kids[0]);n.info={"type":"int","lv":False};return n.info
        if n.k=="assign":
            lhs=n.kids[0]
            while lhs.k=="group":lhs=lhs.kids[0]
            if lhs.k!="id":error("TYPE_ERROR","assignment target must be an identifier",n.kids[0].t)
            if lhs.v in self.funcs and not self.local_symbol(lhs.v):error("TYPE_ERROR",f"function {lhs.v} is not a modifiable variable",lhs.t)
            self.as_int(n.kids[1]);self.lookup(lhs);n.info={"type":"int","lv":False};return n.info
        if n.k=="binary":
            self.as_int(n.kids[0]);self.as_int(n.kids[1]);n.info={"type":"int","lv":False};return n.info
        error("TYPE_ERROR","unsupported expression",n.t)

@dataclass
class Ins:op:str;a:object=None;b:object=None;c:object=None
class IR:
    def __init__(self,sem):self.sem=sem;self.code=[];self.nt=0;self.nl=0;self.slots=[];self.dead=False
    def tmp(self):x=f"t{self.nt}";self.nt+=1;return x
    def lab(self):x=f"L{self.nl}";self.nl+=1;return x
    def emit(self,*a):
        if a[0]=="label":
            self.code.append(Ins(*a));self.dead=False;return
        if self.dead:return
        self.code.append(Ins(*a))
        if a[0] in ("branch","jump","return"):self.dead=True
    def expr(self,n):
        if n.k=="group":return self.expr(n.kids[0])
        if n.k=="int":return str(n.v)
        if n.k=="id":
            d=self.tmp();self.emit("read",d,n.info["sym"]["id"]);return d
        if n.k=="call":
            xs=[self.expr(x) for x in n.kids];d=None if n.info["type"]=="void" else self.tmp();self.emit("call",d,n.v,xs);return d
        if n.k=="assign":
            v=self.expr(n.kids[1]);lhs=n.kids[0]
            while lhs.k=="group":lhs=lhs.kids[0]
            self.emit("copy",lhs.info["sym"]["id"],v);return v
        if n.k=="unary":
            v=self.expr(n.kids[0])
            if n.v=="+":return v
            d=self.tmp();self.emit("neg" if n.v=="-" else "not",d,v);return d
        if n.v in ("&&","||"):
            d=self.tmp();yes,no,end=self.lab(),self.lab(),self.lab();self.cond(n,yes,no);self.emit("label",yes);self.emit("copy",d,"1");self.emit("jump",end);self.emit("label",no);self.emit("copy",d,"0");self.emit("label",end);return d
        a=self.expr(n.kids[0]);b=self.expr(n.kids[1]);d=self.tmp();self.emit("bin",d,[n.v,a,b]);return d
    def cond(self,n,y,no):
        if n.k=="group":return self.cond(n.kids[0],y,no)
        if n.k=="binary" and n.v=="&&":
            m=self.lab();self.cond(n.kids[0],m,no);self.emit("label",m);self.cond(n.kids[1],y,no);return
        if n.k=="binary" and n.v=="||":
            m=self.lab();self.cond(n.kids[0],y,m);self.emit("label",m);self.cond(n.kids[1],y,no);return
        self.emit("branch",self.expr(n),y,no)
    def stmt(self,n,loops):
        if n.k=="block":
            for s in n.kids:
                if s.k=="decl":
                    v=s.info["sym"]["id"];self.slots.append(v)
                    if s.kids:self.emit("copy",v,self.expr(s.kids[0]))
                else:self.stmt(s,loops)
        elif n.k=="exprstmt":
            if n.kids:self.expr(n.kids[0])
        elif n.k=="return":self.emit("return",self.expr(n.kids[0]) if n.kids else None)
        elif n.k=="if":
            y,no=self.lab(),self.lab();end=self.lab() if len(n.kids)>2 else no
            self.cond(n.kids[0],y,no);self.emit("label",y);self.stmt(n.kids[1],loops);self.emit("jump",end)
            if len(n.kids)>2:self.emit("label",no);self.stmt(n.kids[2],loops);self.emit("label",end)
            else:self.emit("label",no)
        elif n.k=="while":
            test,b,end=self.lab(),self.lab(),self.lab();self.emit("label",test);self.cond(n.kids[0],b,end);self.emit("label",b);self.stmt(n.kids[1],loops+[(end,test)]);self.emit("jump",test);self.emit("label",end)
        elif n.k=="for":
            init,cond,upd,b=n.kids
            if init.k=="decl":
                v=init.info["sym"]["id"];self.slots.append(v)
                if init.kids:self.emit("copy",v,self.expr(init.kids[0]))
            elif init.kids:self.expr(init.kids[0])
            test,body,step,end=self.lab(),self.lab(),self.lab(),self.lab();self.emit("label",test)
            if cond:self.cond(cond,body,end)
            else:self.emit("jump",body)
            self.emit("label",body);self.stmt(b,loops+[(end,step)]);self.emit("label",step)
            if upd:self.expr(upd)
            self.emit("jump",test);self.emit("label",end)
        elif n.k=="break":self.emit("jump",loops[-1][0])
        elif n.k=="continue":self.emit("jump",loops[-1][1])
    def build(self):
        fs=[]
        for f in self.sem.p.kids:
            if not f.v["definition"]:continue
            self.code=[];self.nt=self.nl=0;self.slots=[];self.dead=False;ps=[p.info["sym"]["id"] for p in f.v["params"]]
            self.stmt(f.kids[0],[]);fs.append({"name":f.v["name"],"ret":f.v["ret"],"params":ps,"slots":list(dict.fromkeys(ps+self.slots)),"code":self.code})
        return fs

def dump_ir(fs):
    out=[]
    for f in fs:
        out.append(f"function {f['ret']} {f['name']}({', '.join(f['params'])})")
        for i in f["code"]:
            if i.op=="label":out.append(f"{i.a}:")
            elif i.op=="read":out.append(f"  {i.a} := read {i.b}")
            elif i.op=="copy":out.append(f"  {i.a} := {i.b}")
            elif i.op=="bin":out.append(f"  {i.a} := {i.b[0]} {i.b[1]} {i.b[2]}")
            elif i.op=="call":out.append(f"  {i.a+' := ' if i.a else ''}call {i.b}({', '.join(i.c)})")
            elif i.op=="branch":out.append(f"  branch {i.a} ? {i.b} : {i.c}")
            elif i.op=="jump":out.append(f"  jump {i.a}")
            elif i.op=="return":out.append(f"  return{(' '+i.a) if i.a is not None else ''}")
            else:out.append(f"  {i.op} {i.a} {i.b}")
        out.append("end")
    return "\n".join(out)

def lower_llvm(fs):
    out=['; C Minor LLVM IR generated from independent student IR','target triple = "x86_64-pc-linux-gnu"','']
    for f in fs:
        ps=", ".join(f"i32 %arg{i}" for i in range(len(f["params"])))
        out.extend([f"define {'i32' if f['ret']=='int' else 'void'} @{f['name']}({ps}) {{","entry:"])
        for s in f["slots"]:out.append(f"  %{s} = alloca i32, align 4")
        definitions={}
        for ins in f["code"]:
            if ins.op in ("read","copy","neg","not","bin","call") and ins.a is not None:
                definitions[ins.a]=definitions.get(ins.a,0)+1
        mutable_temps={name for name,count in definitions.items() if count>1 and str(name).startswith("t")}
        for name in sorted(mutable_temps,key=lambda x:int(str(x)[1:])):
            out.append(f"  %mem_{name} = alloca i32, align 4")
        for i,s in enumerate(f["params"]):out.append(f"  store i32 %arg{i}, ptr %{s}, align 4")
        reg=0;terminated=False
        def fresh():
            nonlocal reg
            z=f"%r{reg}";reg+=1;return z
        def val(x):return f"%{x}" if str(x).startswith("t") else str(x)
        def read(x):
            if x in mutable_temps:
                q=fresh();out.append(f"  {q} = load i32, ptr %mem_{x}, align 4");return q
            if not str(x).startswith("v"):return val(x)
            q=fresh();out.append(f"  {q} = load i32, ptr %{x}, align 4");return q
        def write(dest,expression):
            if dest in mutable_temps:
                q=fresh();out.append(f"  {q} = {expression}");out.append(f"  store i32 {q}, ptr %mem_{dest}, align 4")
            else:out.append(f"  %{dest} = {expression}")
        for ins in f["code"]:
            op,a,b,c=ins.op,ins.a,ins.b,ins.c
            if op=="label":
                if not terminated:out.append(f"  br label %{a}")
                out.append(f"{a}:");terminated=False
            elif terminated:continue
            elif op=="read":write(a,f"load i32, ptr %{b}, align 4")
            elif op=="copy":
                z=read(b)
                out.append(f"  store i32 {z}, ptr %{a}, align 4") if str(a).startswith("v") else write(a,f"add i32 {z}, 0")
            elif op=="neg":write(a,f"sub i32 0, {read(b)}")
            elif op=="not":
                q=fresh();out.append(f"  {q} = icmp eq i32 {read(b)}, 0");write(a,f"zext i1 {q} to i32")
            elif op=="bin":
                x,y=read(b[1]),read(b[2]);cm={"<":"slt","<=":"sle",">":"sgt",">=":"sge","==":"eq","!=":"ne"};ar={"+":"add","-":"sub","*":"mul","/":"sdiv","%":"srem"}
                if b[0] in cm:
                    q=fresh();out.append(f"  {q} = icmp {cm[b[0]]} i32 {x}, {y}");write(a,f"zext i1 {q} to i32")
                else:write(a,f"{ar[b[0]]} i32 {x}, {y}")
            elif op=="call":
                args=", ".join(f"i32 {read(x)}" for x in c);rt=next(x["ret"] for x in fs if x["name"]==b)
                if a and a in mutable_temps:
                    q=fresh();out.append(f"  {q} = call i32 @{b}({args})");out.append(f"  store i32 {q}, ptr %mem_{a}, align 4")
                else:out.append(f"  {'%'+a+' = ' if a else ''}call {'i32' if rt=='int' else 'void'} @{b}({args})")
            elif op=="branch":
                q=fresh();out.extend([f"  {q} = icmp ne i32 {read(a)}, 0",f"  br i1 {q}, label %{b}, label %{c}"]);terminated=True
            elif op=="jump":out.append(f"  br label %{a}");terminated=True
            elif op=="return":out.append("  ret void" if a is None else f"  ret i32 {read(a)}");terminated=True
        if not terminated:out.append("  ret void" if f["ret"]=="void" else "  ret i32 0")
        out.extend(["}",""])
    return "\n".join(out)

def dump_tokens(ts):return "\n".join(f"{t.loc()} {t.kind} {json.dumps(t.value)}" for t in ts if t.kind!="EOF")
def dump_symbols(s):
    rows=["functions:"]
    for name,d in s.funcs.items():
        ret,argc=d["sig"];rows.append(f"  {name}: {ret} ({', '.join(['int']*argc) if argc else 'void'}) definitions={d['defs']} at {d['tok'].line}:{d['tok'].col}")
    rows.append("scopes:")
    rows.extend(f"  {x['id']} kind={x['kind']} parent={x['parent'] or '-'} depth={x['depth']} function={x['function']}" for x in s.scope_records)
    rows.append("objects:")
    rows.extend(f"  {x['id']} {x['kind']} {x['name']} scope={x['scope']} depth={x['depth']} at {x['line']}:{x['col']}" for x in s.symbols)
    rows.append("resolutions:")
    rows.extend(f"  {n.t.line}:{n.t.col} {n.v} -> {target}" for n,kind,target in s.refs)
    return "\n".join(rows)
def find_llc():
    names=["llc-23","llc"]+[f"llc-{v}" for v in range(24,9,-1) if v!=23]
    return next((path for name in names if (path:=shutil.which(name))),None)
def gnu_compatible_assembly(text):
    # LLVM 23.1.8 emits .prefalign, which GNU as does not recognize.
    # Convert its x86 NOP alignment form to the GNU .p2align byte-fill form.
    return re.sub(r"\.prefalign\s+(\d+),\s*\.Lfunc_end\d+,\s*nop",r".p2align \1, 0x90",text)
def capabilities():
    exe=find_llc()
    if not exe:return f"C Minor {VERSION}\nTarget: Linux x86-64, System V AMD64, ELF\nBackend: LLVM llc (unavailable)\nSource forms: one .cm or .c file; int32 locals/parameters/results; int and void functions\nPreprocessing: disabled\nLimits: 32 KiB; 4000 tokens; 16 block/expression nesting levels; 32 functions; 6 parameters/function; 64 locals/block; 2048 source characters/line\nOptional extensions: none\n"
    try:
        p=subprocess.run([exe,"--version"],capture_output=True,text=True,timeout=2);text=p.stdout+"\n"+p.stderr
        m=re.search(r"LLVM version\s+([^\s]+)",text)
        v=m.group(1) if p.returncode==0 and m else (next((line.strip() for line in text.splitlines() if line.strip()),"unknown") if p.returncode==0 else "unavailable")
    except (OSError,subprocess.SubprocessError):v="unavailable"
    return f"C Minor {VERSION}\nTarget: Linux x86-64, System V AMD64, ELF\nBackend: LLVM llc ({v})\nSource forms: one .cm or .c file; int32 locals/parameters/results; int and void functions\nPreprocessing: disabled\nLimits: 32 KiB; 4000 tokens; 16 block/expression nesting levels; 32 functions; 6 parameters/function; 64 locals/block; 2048 source characters/line\nOptional extensions: none\n"
def compile_source(path):
    try:data=Path(path).read_bytes()
    except OSError as e:error("IO_ERROR",str(e))
    if len(data)>32768:error("LIMIT_ERROR","source exceeds 32 KiB")
    try:s=data.decode("utf-8")
    except UnicodeDecodeError as e:
        prefix=data[:e.start];line=prefix.count(b"\n")+1;col=len(prefix.rsplit(b"\n",1)[-1])+1
        error("LEXICAL_ERROR","source is not valid UTF-8",Token("","",str(path),line,col,line,col))
    for line_no,line in enumerate(s.split("\n"),1):
        if line.endswith("\r"):line=line[:-1]
        if len(line)>2048:error("LIMIT_ERROR","source line exceeds 2048 characters",Token("","",str(path),line_no,2049,line_no,2050))
    ts=Lexer(s,str(path)).scan()
    if len(ts)-1>4000:error("LIMIT_ERROR","source exceeds 4000 tokens",ts[-1])
    try:p=Parser(ts).parse();sem=Semantics(p).run();ir=IR(sem).build()
    except RecursionError:error("LIMIT_ERROR","source nesting exceeds the supported parser depth")
    return ts,p,sem,ir

def main(argv=None):
    a=list(sys.argv[1:] if argv is None else argv)
    if a in (["--help"],["-h"]):print("usage: cminorcc [action] [--backend=llvm] input.cm [-o PATH]\nactions: --check --dump-tokens --dump-ast --dump-symbols --dump-ir --emit-backend-ir --capabilities");return 0
    if a==["--version"]:print(f"cminorcc {VERSION}");return 0
    if a==["--capabilities"]:print(capabilities(),end="");return 0
    actions={"--check","--dump-tokens","--dump-ast","--dump-symbols","--dump-ir","--emit-backend-ir"};picked=[x for x in a if x in actions]
    if len(picked)>1:print("error[COMMAND_ERROR]: select only one action",file=sys.stderr);return 2
    action=picked[0] if picked else None
    outarg=a.index("-o") if "-o" in a else -1
    srcs=[x for i,x in enumerate(a) if not x.startswith("-") and (outarg<0 or i!=outarg+1)]
    if len(srcs)!=1 or Path(srcs[0]).suffix.lower() not in (".cm",".c"):print("error[COMMAND_ERROR]: provide exactly one .cm/.c source",file=sys.stderr);return 2
    source=srcs[0];output=None
    if "-o" in a:
        i=a.index("-o")
        if i+1>=len(a):print("error[COMMAND_ERROR]: -o requires a path",file=sys.stderr);return 2
        output=a[i+1]
    if output and action and action not in ("--emit-backend-ir",):
        print("error[COMMAND_ERROR]: -o is supported only for compilation or --emit-backend-ir",file=sys.stderr);return 2
    extra=[x for x in a if x not in actions and x not in (source,"-o",output) and not x.startswith("--backend=")]
    if extra or any(x!="--backend=llvm" for x in a if x.startswith("--backend=")):print("error[COMMAND_ERROR]: unsupported option/backend",file=sys.stderr);return 2
    try:
        ts,p,sem,ir=compile_source(source)
        if action=="--check":return 0
        dumps={"--dump-tokens":dump_tokens(ts),"--dump-ast":ast_dump(p),"--dump-symbols":dump_symbols(sem),"--dump-ir":dump_ir(ir)}
        if action in dumps:print(dumps[action]);return 0
        il=lower_llvm(ir)
        if action=="--emit-backend-ir":
            if output:Path(output).write_text(il,encoding="utf-8")
            else:print(il,end="")
            return 0
        dest=Path(output) if output else Path(source).with_suffix(".s")
        try:
            with tempfile.TemporaryDirectory(prefix="cminorcc-") as td:
                ll=Path(td)/"input.ll";asm=Path(td)/"out.s";ll.write_text(il,encoding="utf-8")
                llc=find_llc()
                if not llc:error("BACKEND_ERROR","LLVM llc executable was not found (looked for llc-23 and llc)")
                command=[llc,"-O0","-mtriple=x86_64-pc-linux-gnu","-filetype=asm",str(ll),"-o",str(asm)]
                p=subprocess.run(command,capture_output=True,text=True,timeout=30)
                if p.returncode:error("BACKEND_ERROR",f"command {command!r} exited {p.returncode}: {p.stderr.strip()}")
                assembly=gnu_compatible_assembly(asm.read_text(encoding="utf-8"))
                dest.parent.mkdir(parents=True,exist_ok=True)
                fd,staged_name=tempfile.mkstemp(prefix=dest.name+".",suffix=".tmp",dir=str(dest.parent));os.close(fd)
                try:Path(staged_name).write_text(assembly,encoding="utf-8");os.replace(staged_name,dest)
                finally:
                    if os.path.exists(staged_name):os.unlink(staged_name)
            return 0
        except FileNotFoundError:error("BACKEND_ERROR","LLVM llc executable was not found")
        except subprocess.TimeoutExpired:error("BACKEND_ERROR","LLVM llc timed out")
        except OSError as e:error("IO_ERROR",str(e))
    except CompileError as e:
        for code,msg,tok in e.diagnostics:
            print((f"{tok.loc()}: " if tok else "")+f"error[{code}]: {msg}",file=sys.stderr)
        return 1
    except RecursionError:print("error[LIMIT_ERROR]: source nesting exceeds the supported parser depth",file=sys.stderr);return 1
    except MemoryError:print("error[LIMIT_ERROR]: insufficient memory to process source",file=sys.stderr);return 1
    except OSError as e:print(f"error[IO_ERROR]: {e}",file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
