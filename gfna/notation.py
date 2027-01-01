"""Parse a safe subset of the GFNA notation.

Safe recursive-descent parser of a documented *subset* of article
notation.

No eval, Python execution, stateful assignments, or arbitrary callable
syntax. D/R/B repeated generators aggregate by default; V(...) requests
raw readings. REPEAT(nG, p, L, e) applies its condition to each of the n
readings of G, never to their total.
"""

from __future__ import annotations

import operator
import re
from collections.abc import Callable, Hashable
from typing import cast

from .core import (
    Binary,
    Constant,
    Die,
    Effect,
    Expr,
    Spinner,
    concat10,
)

_TOKEN = re.compile(
    r"\s*(?i:(CONCAT10|\d+|[A-Za-z_]+|>=|<=|==|!=|[+*\-(),\[\]:<>]))"
)
type ParsedExpr = Expr[int] | Expr[tuple[int, ...]]
_CMP: dict[str, Callable[[int, int], bool]] = {
    ">=": operator.ge,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    "<": operator.lt,
}
_EFFECTS: dict[str, Effect] = {
    "REPLACE": "replace",
    "ADD": "add",
    "KH": "keep_highest",
    "KL": "keep_lowest",
}


class NotationError(ValueError):
    """Indicate invalid or unsupported textual notation."""


def _scalar(expr: ParsedExpr) -> Expr[int]:
    """Narrow a textual operand whose required shape is scalar.

    The grammar supplies the expected shape; the evaluator retains its
    runtime checks, so an incorrectly shaped expression still fails.
    """
    return cast(Expr[int], expr)


def _vector(expr: ParsedExpr) -> Expr[tuple[int, ...]]:
    """Narrow the expected operand shape.

    Narrow a textual operand to the vector expected by an operation.
    """
    return cast(Expr[tuple[int, ...]], expr)


class _Parser:
    """Parse a token stream.

    Maintain a token cursor and implement recursive-descent parsing.
    """

    def __init__(self, text: str) -> None:
        """Tokenize the complete input and initialize the cursor.

        Every non-whitespace character must belong to the DSL grammar.
        Tokens are normalized to uppercase for case-insensitive syntax.
        """
        self.tokens: list[str] = []
        i = 0
        while i < len(text):
            if not text[i:].strip():
                break
            m = _TOKEN.match(text, i)
            if m is None:
                raise NotationError(f"invalid token at character {i}")
            self.tokens.append(m[1].upper())
            i = m.end()
        self.i = 0

    def peek(self) -> str | None:
        """Inspect the next token.

        Inspect the next token without advancing the parser cursor.
        """
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, expected: str | None = None) -> str:
        """Consume the next token.

        Consume one token, optionally requiring a particular spelling.
        """
        tok = self.peek()
        if tok is None or (expected is not None and tok != expected):
            raise NotationError(f"expected {expected or 'token'}, found {tok}")
        self.i += 1
        return tok

    def accept(self, tok: str) -> bool:
        """Consume an optional token only when it matches."""
        if self.peek() == tok:
            self.take()
            return True
        return False

    def integer(self) -> int:
        """Parse a signed integer without invoking Python evaluation."""
        sign = -1 if self.accept("-") else 1
        s = self.take()
        if not s.isdigit():
            raise NotationError(f"expected integer, found {s}")
        return sign * int(s)

    def parse(self) -> ParsedExpr:
        """Parse one complete expression and reject trailing tokens."""
        result = self.expr()
        if self.peek() is not None:
            raise NotationError(f"unexpected token {self.peek()}")
        return result

    def expr(self) -> ParsedExpr:
        """Parse additions and subtractions at the lowest precedence."""
        result = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            rhs = self.term()
            result = (
                _scalar(result) + _scalar(rhs)
                if op == "+"
                else _scalar(result) - _scalar(rhs)
            )
        return result

    def term(self) -> ParsedExpr:
        """Parse multiplication before additive operations."""
        result = self.atom()
        while self.accept("*"):
            result = _scalar(result) * _scalar(self.atom())
        return result

    def generator(self, count: int = 1, vector: bool = False) -> ParsedExpr:
        """Parse a generator and choose aggregate or vector readings."""
        # Raw vectors preserve the readings of each independent draw;
        # ordinary notation aggregates them using the additive identity.
        repeated = self.source().repeat(count)
        return repeated if vector else repeated.sum()

    def source(self) -> Expr[int]:
        """Parse one generator, without its multiplicity."""
        kind = self.take()
        g: Expr[int]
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
        return g

    def condition(self) -> Callable[[int], bool]:
        """Parse a comparison on one reading x."""
        self.take("X")
        comparator = self.take()
        if comparator not in _CMP:
            raise NotationError("expected a comparison after x")
        limit = self.integer()
        return lambda x: _CMP[comparator](x, limit)

    def repetition(self, vector: bool = False) -> ParsedExpr:
        """Parse the arguments of REPEAT, after its name.

        Each reading is repeated on its own before any aggregation.
        """
        self.take("(")
        count = self.integer() if (self.peek() or "").isdigit() else 1
        source = self.source()
        self.take(",")
        predicate = (
            (lambda x: True) if self.accept("TRUE") else self.condition()
        )
        self.take(",")
        limit = self.integer()
        self.take(",")
        effect = self.take()
        if effect not in _EFFECTS:
            raise NotationError(
                f"expected REPLACE, ADD, KH or KL, found {effect}"
            )
        self.take(")")
        again = source.roll_again(
            predicate, limit=limit, effect=_EFFECTS[effect]
        )
        repeated = again.repeat(count)
        return repeated if vector else repeated.sum()

    def faces(self) -> tuple[list[int], list[int] | None]:
        """Expose the indexed face readings.

        Parse custom faces and enforce consistent weight declarations.
        """
        values: list[int] = []
        weights: list[int] = []
        # The first entry determines whether every entry needs a weight.
        explicit: bool | None = None
        while True:
            values.append(self.integer())
            weighted = self.accept(":")
            if explicit is None:
                explicit = weighted
            elif explicit != weighted:
                raise NotationError(
                    "do not mix weighted and unweighted entries"
                )
            if weighted:
                weights.append(self.integer())
            if not self.accept(","):
                break
        self.take("]")
        return values, weights if explicit else None

    def raw_vector(self) -> Expr[tuple[int, ...]]:
        """Parse unaggregated readings.

        Parse an unaggregated generator with optional multiplicity, or
        a repetition of one.
        """
        if self.accept("REPEAT"):
            return _vector(self.repetition(True))
        count = self.integer() if (self.peek() or "").isdigit() else 1
        if self.peek() not in ("D", "R", "B"):
            raise NotationError(
                "V expects a generator occurrence, e.g. V(2D6)"
            )
        return _vector(self.generator(count, True))

    def atom(self) -> ParsedExpr:
        """Parse a literal, generator, group, or named operation."""
        tok = self.peek()
        if tok == "-":
            self.take()
            return Constant(0) - _scalar(self.atom())
        if tok == "(":
            self.take()
            result = self.expr()
            self.take(")")
            return result
        if tok is None:
            raise NotationError("unexpected end")
        if tok.isdigit():
            n = self.integer()
            if self.peek() in ("D", "R", "B"):
                return self.generator(n)
            return Constant(n)
        if tok in ("D", "R", "B"):
            return self.generator()
        # Named operations are explicitly whitelisted. No code or
        # arbitrary user-defined function is executed by the parser.
        name = self.take()
        if name == "REPEAT":
            return self.repetition()
        self.take("(")
        if name == "V":
            result = self.raw_vector()
        elif name in ("SUM", "MAX", "MIN", "PRODUCT", "SORT", "ABS"):
            argument = self.expr()
            if name == "ABS":
                result = abs(_scalar(argument))
            else:
                v = _vector(argument)
                operations: dict[str, Callable[[], ParsedExpr]] = {
                    "SUM": v.sum,
                    "MAX": v.max,
                    "MIN": v.min,
                    "PRODUCT": v.product,
                    "SORT": v.sort,
                }
                result = operations[name]()
        elif name in ("KH", "KL", "KTH"):
            k = self.integer()
            self.take(",")
            v = _vector(self.expr())
            result = (
                v.keep_highest(k)
                if name == "KH"
                else v.keep_lowest(k)
                if name == "KL"
                else v.kth(k)
            )
        elif name == "COUNT":
            predicate = self.condition()
            self.take(",")
            result = _vector(self.expr()).count(predicate)
        elif name == "DIFF":
            a = _scalar(self.expr())
            self.take(",")
            result = a - _scalar(self.expr())
        elif name == "CLAMP":
            a = _scalar(self.expr())
            self.take(",")
            low = self.integer()
            self.take(",")
            high = self.integer()
            result = a.clamp(low, high)
        elif name == "CONCAT10":
            args = [_scalar(self.expr())]
            while self.accept(","):
                args.append(_scalar(self.expr()))
            result = concat10(*args)
        else:
            raise NotationError(f"unsupported operation {name}")
        self.take(")")
        return result


def parse(text: str) -> Expr[Hashable]:
    """Parse a GFNA expression.

    Parse a finite scalar/vector dice expression without running Python
    code.
    """
    # A string does not statically reveal the shape of its result.
    return cast(Expr[Hashable], _Parser(text).parse())
