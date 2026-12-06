"""Typed symbolic values used while recording a exqueri program.

The objects here are descriptions of values on wires, never concrete values.
They deliberately reject Python truth conversion so a builder cannot branch on
an unavailable quantum (or shot-classical) result.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from operator import and_, eq, lt, ne, xor
from math import isfinite
from numbers import Real


def _integer(value: object, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be a Python integer.")
    return value


def _angle(value: object) -> float:
    if not isinstance(value, Real):
        raise TypeError("A phase or rotation angle must be a real number.")
    result = float(value)
    if not isfinite(result):
        raise ValueError("A phase or rotation angle must be finite.")
    return result


class _Symbolic:
    def __bool__(self) -> bool:
        raise TypeError("Symbolic values cannot be used as Python conditions.")


class Value(_Symbolic):
    """A Boolean or unsigned operand in a single build and evaluation domain."""

    owner: object
    width: int
    domain: str
    is_bool: bool

    def _literal(self, other: object) -> int:
        if self.is_bool and type(other) is bool:
            return int(other)
        value = _integer(other, "Expression literal")
        if not 0 <= value < 1 << self.width:
            raise ValueError("Expression literal must fit the operand width.")
        return value

    def _bitwise(self, op: str, other: object) -> Expression:
        if isinstance(other, Value):
            if other.owner is not self.owner:
                raise ValueError("Expression operands belong to different program builds.")
            if other.domain != self.domain:
                raise TypeError("Cannot combine quantum and shot-classical operands.")
            if other.is_bool != self.is_bool:
                raise TypeError("Bitwise operands must both be Boolean or both be unsigned.")
            if other.width != self.width:
                raise ValueError("Unsigned bitwise operands must have matching widths.")
        else:
            other = self._literal(other)
        return Expression(op, self, other)

    def __and__(self, other: object) -> Expression:
        return self._bitwise("and", other)

    def __xor__(self, other: object) -> Expression:
        return self._bitwise("xor", other)

    __rand__ = __and__
    __rxor__ = __xor__

    def __ixor__(self, other: object):
        raise TypeError("In-place expression updates are not supported.")

    __iand__ = __ixor__

    def __invert__(self) -> Expression:
        if not self.is_bool:
            raise TypeError("Only Boolean values support complement.")
        return Expression("not", self)

    def _comparison(self, op: str, other: object) -> Value:
        literal = self._literal(other)
        if isinstance(self, Register) and op in ("eq", "ne"):
            return Predicate(self, literal, negated=op == "ne")
        return Expression(op, self, literal)

    def __eq__(self, other: object) -> Value:
        return self._comparison("eq", other)

    def __ne__(self, other: object) -> Value:
        return self._comparison("ne", other)

    def __lt__(self, other: object) -> Value:
        if self.is_bool:
            raise TypeError("Ordering requires an unsigned operand.")
        return self._comparison("lt", other)

    def __mul__(self, coefficient: object) -> PhaseAngle:
        if not self.is_bool or self.domain != "quantum":
            raise TypeError("Phase scaling requires a quantum Boolean.")
        return PhaseAngle(_angle(coefficient), self)

    __rmul__ = __mul__


@dataclass(frozen=True, eq=False)
class Register(Value):
    """A view of qubits ordered from least to most significant bit."""

    owner: object
    wires: tuple[int, ...]
    is_bool: bool = False
    domain = "quantum"

    @property
    def width(self) -> int:
        return len(self.wires)

    def __getitem__(self, index: int) -> Register:
        _integer(index, "Register index")
        if not 0 <= index < self.width:
            raise IndexError("Register index is outside the register width.")
        return Register(self.owner, (self.wires[index],), is_bool=True)

    def __iter__(self) -> Iterator[Register]:
        return (self[index] for index in range(self.width))


@dataclass(frozen=True, eq=False)
class Measurement(Value):
    """The classical bit positions written by one register measurement."""

    owner: object
    clbits: tuple[int, ...]
    is_bool: bool = False
    domain = "classical"

    @property
    def width(self) -> int:
        return len(self.clbits)


@dataclass(frozen=True, eq=False)
class Predicate(Value):
    """Direct register comparison with a dedicated controlled-phase lowering."""

    register: Register
    value: int
    negated: bool = False
    domain = "quantum"
    width = 1
    is_bool = True

    @property
    def owner(self) -> object:
        return self.register.owner


@dataclass(frozen=True, eq=False)
class Expression(Value):
    """A pure operation whose leaves identify live wires or saved measurements."""

    op: str
    left: Value
    right: Value | int | None = None

    @property
    def domain(self) -> str:
        return self.left.domain

    @property
    def owner(self) -> object:
        return self.left.owner

    @property
    def is_bool(self) -> bool:
        return self.op in ("eq", "ne", "lt", "not") or self.left.is_bool

    @property
    def width(self) -> int:
        return 1 if self.is_bool else self.left.width


@dataclass(frozen=True, eq=False)
class PhaseAngle(_Symbolic):
    angle: float
    predicate: Value


_BINARY = {"and": and_, "xor": xor, "eq": eq, "ne": ne, "lt": lt}


def evaluate(value: Value | int, memory: int) -> int | bool:
    """Evaluate against one packed basis label or one shot's classical memory."""
    if isinstance(value, int):
        return value
    if isinstance(value, Expression):
        left = evaluate(value.left, memory)
        if value.op == "not":
            return not left
        assert value.right is not None
        result = _BINARY[value.op](left, evaluate(value.right, memory))
        return bool(result) if value.is_bool else result
    if isinstance(value, Predicate):
        return (evaluate(value.register, memory) == value.value) != value.negated
    if isinstance(value, Register):
        positions = value.wires
    elif isinstance(value, Measurement):
        positions = value.clbits
    else:
        raise TypeError("Expected a register, measurement, or expression.")
    return sum(((memory >> bit) & 1) << index for index, bit in enumerate(positions))


def _wire_references(value: Value) -> Iterator[int]:
    if isinstance(value, Expression):
        yield from _wire_references(value.left)
        if isinstance(value.right, Value):
            yield from _wire_references(value.right)
    elif isinstance(value, Predicate):
        yield from value.register.wires
    elif isinstance(value, Register):
        yield from value.wires
    else:
        raise TypeError("A quantum phase requires quantum source wires.")


def source_wires(value: Value) -> tuple[int, ...]:
    """Collect physical wires in encounter order, merging aliased references."""
    return tuple(dict.fromkeys(_wire_references(value)))
