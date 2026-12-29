"""Safe recursive-descent parser of a documented *subset* of article notation.

No eval, Python execution, stateful assignments, or arbitrary callable syntax.
D/R/B repeated generators aggregate by default; V(...) requests raw readings.
"""
from __future__ import annotations
import re
import operator
from .core import Constant, Die, Spinner, Binary, concat10, Expr

_TOKEN = re.compile(r"\s*(?i:(CONCAT10|\d+|[A-Za-z_]+|>=|<=|==|!=|[+*\-(),\[\]:<>]))")
_CMP = {">=": operator.ge, "<=": operator.le, "==": operator.eq,
        "!=": operator.ne, ">": operator.gt, "<": operator.lt}

class NotationError(ValueError):
    pass

class _Parser:
    def __init__(self, text):
        self.tokens = []
        i = 0
        while i < len(text):
            if not text[i:].strip():
                break
            m = _TOKEN.match(text,i)
            if m is None:
                raise NotationError(f"invalid token at character {i}")
            self.tokens.append(m[1].upper())
            i = m.end()
        self.i = 0

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, expected=None):
        tok = self.peek()
        if tok is None or (expected is not None and tok != expected):
            raise NotationError(f"expected {expected or 'token'}, found {tok}")
        self.i += 1
        return tok

    def accept(self, tok):
        if self.peek() == tok:
            self.take()
            return True
        return False

    def integer(self):
        sign = -1 if self.accept("-") else 1
        s = self.take()
        if not s.isdigit():
            raise NotationError(f"expected integer, found {s}")
        return sign*int(s)

    def parse(self):
        result = self.expr()
        if self.peek() is not None:
            raise NotationError(f"unexpected token {self.peek()}")
        return result

    def expr(self):
        result = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            rhs = self.term()
            result = result+rhs if op == "+" else result-rhs
        return result

    def term(self):
        result = self.atom()
        while self.accept("*"):
            result = result * self.atom()
        return result

    def generator(self, count=1, vector=False):
        kind = self.take()
        if kind == "D":
            if self.accept("["):
                values, weights = self.faces()
                g = Die(faces=values, weights=weights)
            else:
                g = Die(self.integer())
        elif kind == "R":
            self.take("[")
            values, weights = self.faces()
            g = Spinner(values, weights=weights)
        elif kind == "B":
            g = Binary()
        else:
            raise NotationError(f"expected D, R or B, got {kind}")
        repeated = g.repeat(count)
        return repeated if vector else repeated.sum()

    def faces(self):
        values, weights, explicit = [], [], None
        while True:
            values.append(self.integer())
            weighted = self.accept(":")
            if explicit is None:
                explicit = weighted
            elif explicit != weighted:
                raise NotationError("do not mix weighted and unweighted entries")
            if weighted:
                weights.append(self.integer())
            if not self.accept(","):
                break
        self.take("]")
        return values, weights if explicit else None

    def raw_vector(self):
        count = self.integer() if (self.peek() or "").isdigit() else 1
        if self.peek() not in ("D","R","B"):
            raise NotationError("V expects a generator occurrence, e.g. V(2D6)")
        return self.generator(count, True)

    def atom(self):
        tok = self.peek()
        if tok == "-":
            self.take()
            return Constant(0)-self.atom()
        if tok == "(":
            self.take()
            result = self.expr()
            self.take(")")
            return result
        if tok is None:
            raise NotationError("unexpected end")
        if tok.isdigit():
            n = self.integer()
            if self.peek() in ("D","R","B"):
                return self.generator(n)
            return Constant(n)
        if tok in ("D","R","B"):
            return self.generator()
        name = self.take()
        self.take("(")
        if name == "V":
            result = self.raw_vector()
        elif name in ("SUM","MAX","MIN","PRODUCT","SORT","ABS"):
            v = self.expr()
            result = {"SUM":v.sum, "MAX":v.max, "MIN":v.min,
                      "PRODUCT":v.product,"SORT":v.sort,"ABS":lambda:abs(v)}[name]()
        elif name in ("KH","KL","KTH"):
            k=self.integer();self.take(",")
            v=self.expr()
            result = (v.keep_highest(k) if name=="KH" else
                      v.keep_lowest(k) if name=="KL" else v.kth(k))
        elif name == "COUNT":
            self.take("X")
            comparator = self.take()
            if comparator not in _CMP:
                raise NotationError("COUNT requires a comparison after x")
            limit = self.integer()
            self.take(",")
            result = self.expr().count(lambda x: _CMP[comparator](x,limit))
        elif name == "DIFF":
            a=self.expr();self.take(",")
            result=a-self.expr()
        elif name == "CLAMP":
            a=self.expr();self.take(",")
            low=self.integer();self.take(",")
            high=self.integer()
            result=a.clamp(low,high)
        elif name == "CONCAT10":
            args=[self.expr()]
            while self.accept(","):
                args.append(self.expr())
            result=concat10(*args)
        else:
            raise NotationError(f"unsupported operation {name}")
        self.take(")")
        return result


def parse(text: str) -> Expr:
    """Parse a finite scalar/vector dice expression without running Python code."""
    return _Parser(text).parse()
