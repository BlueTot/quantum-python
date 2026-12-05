"""Program recording and typed handles, independent of simulator execution.

The active builder is scoped to a single synchronous ``Program.build`` call.
Recorded operations and returned handles are immutable; execution is delegated
to the runtime only when a built program is run or exported.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import update_wrapper
from inspect import iscoroutinefunction, isgeneratorfunction
from math import isfinite
from numbers import Real
from typing import Callable, Iterator, TypeAlias


class _Symbolic:
    def __bool__(self) -> bool:
        raise TypeError("Symbolic values cannot be used as Python conditions.")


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


@dataclass(frozen=True, eq=False)
class Register(_Symbolic):
    """A view of qubits ordered from least to most significant bit."""

    owner: object
    wires: tuple[int, ...]

    @property
    def width(self) -> int:
        return len(self.wires)

    def __getitem__(self, index: int) -> Register:
        _integer(index, "Register index")
        if not 0 <= index < self.width:
            raise IndexError("Register index is outside the register width.")
        return Register(self.owner, (self.wires[index],))

    def __iter__(self) -> Iterator[Register]:
        return (self[index] for index in range(self.width))

    def __eq__(self, other: object) -> Predicate:
        return self._predicate(other, negated=False)

    def __ne__(self, other: object) -> Predicate:
        return self._predicate(other, negated=True)

    def _predicate(self, value: object, *, negated: bool) -> Predicate:
        _integer(value, "Comparison constant")
        if not 0 <= value < 2**self.width:
            raise ValueError("Comparison constant must fit the register width.")
        return Predicate(self, value, negated)


@dataclass(frozen=True, eq=False)
class Predicate(_Symbolic):
    """A pure equality or inequality test over the register's current wires."""

    register: Register
    value: int
    negated: bool = False

    def __rmul__(self, angle: float) -> PhaseAngle:
        return PhaseAngle(_angle(angle), self)

    def __mul__(self, angle: float) -> PhaseAngle:
        return self.__rmul__(angle)


@dataclass(frozen=True, eq=False)
class PhaseAngle(_Symbolic):
    """A real coefficient multiplied by a Boolean predicate."""

    angle: float
    predicate: Predicate


@dataclass(frozen=True, eq=False)
class Measurement(_Symbolic):
    """A deferred per-shot unsigned value, not a concrete Python integer."""

    owner: object
    clbits: tuple[int, ...]


@dataclass(frozen=True)
class Operation:
    """One immutable instruction in the small recording representation."""

    kind: str
    wires: tuple[int, ...] = ()
    clbits: tuple[int, ...] = ()
    angle: float = 0.0
    predicate: Predicate | None = None
    body: tuple[Operation, ...] = ()
    inverse: bool = False


Output: TypeAlias = Measurement | tuple["Output", ...] | None


@dataclass(frozen=True)
class BuiltProgram:
    """An independent program snapshot ready for export or repeated execution."""

    num_qubits: int
    num_clbits: int
    operations: tuple[Operation, ...]
    output: Output

    def to_qiskit(self):
        """Return a newly lowered Qiskit circuit without executing it."""
        from .runtime import to_qiskit

        return to_qiskit(self)

    def run(self, *, backend: str = "ideal", shots: int = 1024, seed: int | None = None):
        """Execute independent shots using the selected runtime backend."""
        from .runtime import run

        return run(self, backend=backend, shots=shots, seed=seed)


class Builder:
    """Mutable state confined to one build, with transactional unitary capture."""

    def __init__(self) -> None:
        self.owner = object()
        self.operations: list[Operation] = []
        self.num_qubits = 0
        self.num_clbits = 0
        self._terminal = False
        self._unitary_depth = 0

    def check_register(self, register: Register) -> None:
        if not isinstance(register, Register):
            raise TypeError("Expected a quantum register from this program.")
        if register.owner is not self.owner:
            raise ValueError("Quantum register belongs to another program build.")

    def emit(self, operation: Operation) -> None:
        if self._terminal and operation.kind != "measure":
            raise ValueError("Only terminal measurements are supported; no later gates are allowed.")
        if operation.kind == "measure":
            if self._unitary_depth:
                raise ValueError("Measurement is not allowed inside a unitary.")
            self._terminal = True
        self.operations.append(operation)

    @contextmanager
    def capture_unitary(self) -> Iterator[list[Operation]]:
        """Capture a body without appending it; callers commit successful bodies."""
        if self._terminal:
            raise ValueError("A unitary cannot follow terminal measurement.")
        parent = self.operations
        body: list[Operation] = []
        self.operations = body
        self._unitary_depth += 1
        try:
            yield body
        finally:
            self._unitary_depth -= 1
            self.operations = parent

    def allocate(self, width: int, init: int) -> Register:
        if self._unitary_depth:
            raise ValueError("Private allocation inside a unitary requires scratch cleanup verification, which is not supported yet.")
        if self._terminal:
            raise ValueError("Allocation cannot follow terminal measurement.")
        register = Register(self.owner, tuple(range(self.num_qubits, self.num_qubits + width)))
        self.num_qubits += width
        for index, wire in enumerate(register.wires):
            if (init >> index) & 1:
                self.emit(Operation("x", wires=(wire,)))
        return register


_active_builder: ContextVar[Builder | None] = ContextVar("qython_builder", default=None)


def current_builder() -> Builder:
    """Get the active builder or explain that operations require a program."""
    builder = _active_builder.get()
    if builder is None:
        raise RuntimeError("Quantum operations must be called while building a program.")
    return builder


def _validate_output(value: object, builder: Builder) -> Output:
    if value is None:
        return None
    if isinstance(value, Measurement):
        if value.owner is not builder.owner:
            raise ValueError("Measurement output belongs to another program build.")
        return value
    if isinstance(value, tuple):
        return tuple(_validate_output(item, builder) for item in value)
    raise TypeError("A program must return measurement outputs, tuples of outputs, or None.")


class Program:
    """A Python builder that runs only when explicitly invoked through build()."""

    def __init__(self, function: Callable[..., object]) -> None:
        if not callable(function) or iscoroutinefunction(function) or isgeneratorfunction(function):
            raise TypeError("A program requires a synchronous Python builder function.")
        self._function = function
        update_wrapper(self, function)

    def build(self, *args: object, **kwargs: object) -> BuiltProgram:
        if _active_builder.get() is not None:
            raise RuntimeError("Nested program builds are not supported; use an ordinary helper or unitary.")
        builder = Builder()
        token = _active_builder.set(builder)
        try:
            output = _validate_output(self._function(*args, **kwargs), builder)
            return BuiltProgram(builder.num_qubits, builder.num_clbits, tuple(builder.operations), output)
        finally:
            _active_builder.reset(token)


def program(function: Callable[..., object]) -> Program:
    """Declare a builder without running its body."""
    return Program(function)


def uint(width: int, init: int = 0) -> Register:
    """Allocate a fixed-width unsigned register in a basis state."""
    _integer(width, "Register width")
    _integer(init, "Initial value")
    if width < 1:
        raise ValueError("Register width must be positive.")
    if not 0 <= init < 2**width:
        raise ValueError("Initial value must fit the register width.")
    return current_builder().allocate(width, init)


def bit(init: int = 0) -> Register:
    """Allocate a single qubit in basis state zero or one."""
    return uint(1, init)


def _gate(kind: str, register: Register, *, one_bit: bool = False, angle: float = 0.0) -> None:
    builder = current_builder()
    builder.check_register(register)
    if one_bit and register.width != 1:
        raise ValueError(f"{kind} requires a register with exactly one qubit.")
    builder.emit(Operation(kind, wires=register.wires, angle=angle))


def h(register: Register) -> None:
    """Apply a Hadamard to every qubit in a register."""
    _gate("h", register)


def x(register: Register) -> None:
    """Flip a single qubit."""
    _gate("x", register, one_bit=True)


def z(register: Register) -> None:
    """Negate the amplitude of a single qubit's one component."""
    _gate("z", register, one_bit=True)


def rx(register: Register, theta: float) -> None:
    """Apply exp(-i theta X / 2) to one qubit, with theta in radians."""
    _gate("rx", register, one_bit=True, angle=_angle(theta))


def phase(angle: float | Predicate | PhaseAngle) -> None:
    """Record a global phase or a constant phase conditioned on a predicate."""
    builder = current_builder()
    if isinstance(angle, Predicate):
        angle = PhaseAngle(1.0, angle)
    if isinstance(angle, PhaseAngle):
        builder.check_register(angle.predicate.register)
        builder.emit(Operation("phase", angle=_angle(angle.angle), predicate=angle.predicate))
    else:
        builder.emit(Operation("phase", angle=_angle(angle)))


def measure(register: Register) -> Measurement:
    """Record terminal basis measurement and return a deferred output handle."""
    builder = current_builder()
    builder.check_register(register)
    clbits = tuple(range(builder.num_clbits, builder.num_clbits + register.width))
    builder.emit(Operation("measure", wires=register.wires, clbits=clbits))
    builder.num_clbits += register.width
    return Measurement(builder.owner, clbits)
