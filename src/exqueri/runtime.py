"""Lower recorded programs to Qiskit and decode complete simulator shots.

The backend boundary lives here: building a program never instantiates a
simulator, and exported circuits and returned collections do not share mutable
state with the recorded program or its results.
"""

from cmath import exp
from collections import Counter
from dataclasses import dataclass

from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import DiagonalGate
from qiskit_aer import AerSimulator

from .core import BuiltProgram, Operation, Output
from .expressions import Predicate, Value, evaluate, source_wires

type Sample = int | tuple[Sample, ...] | None


@dataclass(frozen=True)
class Result:
    """Immutable shot outputs; accessors return independent collections."""

    _samples: tuple[Sample, ...]

    def samples(self) -> list[Sample]:
        """Return Python outputs in simulator shot order."""
        return list(self._samples)

    def counts(self) -> dict[Sample, int]:
        """Count complete outputs, retaining correlations in nested tuples."""
        return dict(Counter(self._samples))


def _predicate_phase(
    circuit: QuantumCircuit, predicate: Value, angle: float
) -> None:
    """Synthesize a phase expression without scratch qubits.

    Simple equality/inequality predicates use a compact controlled-phase path;
    composed expressions use a diagonal over their distinct source wires.
    The latter is exponential in source-wire count but keeps the lowering
    faithful without introducing temporary qubits.
    """
    if isinstance(predicate, Predicate):
        wires = predicate.register.wires
        if predicate.negated:
            # exp(i*a*[x != k]) = exp(i*a) * exp(-i*a*[x == k]).
            circuit.global_phase += angle
            angle = -angle
        zero_wires = [wire for index, wire in enumerate(wires)
                      if not (predicate.value >> index) & 1]
        for wire in zero_wires:
            circuit.x(wire)
        if len(wires) == 1:
            circuit.p(angle, wires[0])
        else:
            circuit.mcp(angle, list(wires[:-1]), wires[-1])
        for wire in reversed(zero_wires):
            circuit.x(wire)
        return
    wires = tuple(source_wires(predicate))
    diagonal = []
    for index in range(1 << len(wires)):
        memory = sum(((index >> offset) & 1) << wire
                     for offset, wire in enumerate(wires))
        diagonal.append(exp(1j * angle * evaluate(predicate, memory)))
    circuit.append(DiagonalGate(diagonal), list(wires))


def _append(circuit: QuantumCircuit, operations: tuple[Operation, ...]) -> None:
    for operation in operations:
        match operation.kind:
            case "h" | "x" | "z":
                gate = {"h": circuit.h, "x": circuit.x, "z": circuit.z}[
                    operation.kind
                ]
                for wire in operation.wires:
                    gate(wire)
            case "rx":
                for wire in operation.wires:
                    circuit.rx(operation.angle, wire)
            case "phase":
                if operation.predicate is None:
                    circuit.global_phase += operation.angle
                else:
                    _predicate_phase(circuit, operation.predicate, operation.angle)
            case "measure":
                circuit.measure(list(operation.wires), list(operation.clbits))
            case "unitary":
                body = QuantumCircuit(circuit.num_qubits)
                _append(body, operation.body)
                if operation.inverse:
                    body = body.inverse()
                circuit.compose(body, inplace=True)
            case _:
                raise ValueError(f"Unsupported recorded operation: {operation.kind!r}")


def to_qiskit(program: BuiltProgram) -> QuantumCircuit:
    """Create a fresh Qiskit circuit, including declared measurements."""
    circuit = QuantumCircuit(program.num_qubits, program.num_clbits)
    _append(circuit, program.operations)
    return circuit


def _decode(output: Output, memory: int) -> Sample:
    if output is None:
        return None
    if isinstance(output, tuple):
        return tuple(_decode(item, memory) for item in output)
    return evaluate(output, memory)


def run(
    program: BuiltProgram,
    *,
    backend: str = "ideal",
    shots: int = 1024,
    seed: int | None = None,
) -> Result:
    """Execute independent ideal shots and decode the declared output shape.

    ``seed`` is an optional simulator/transpiler seed for reproducible examples.
    The only supported backend is currently ``"ideal"``; unsupported backends
    fail explicitly rather than silently falling back to simulation.
    """
    if type(shots) is not int:
        raise TypeError("shots must be a positive integer")
    if shots < 1:
        raise ValueError("shots must be a positive integer")
    if seed is not None:
        if type(seed) is not int:
            raise TypeError("seed must be a non-negative integer or None")
        if seed < 0:
            raise ValueError("seed must be a non-negative integer or None")
    if backend != "ideal":
        raise ValueError(f"Unsupported backend {backend!r}; expected 'ideal'")

    circuit = to_qiskit(program)
    if program.num_clbits == 0:
        # With no observations, every shot has the same classical output. This
        # also permits empty builders, which Aer cannot sample as an experiment.
        return Result(tuple(_decode(program.output, 0) for _ in range(shots)))

    simulator = AerSimulator(method="statevector")
    compiled = transpile(circuit, simulator, seed_transpiler=seed)
    result = simulator.run(
        compiled, shots=shots, memory=True, seed_simulator=seed
    ).result()
    if not result.success:
        raise RuntimeError(f"Ideal simulator execution failed: {result.status}")
    memory = result.get_memory(compiled)
    return Result(tuple(
        _decode(program.output, int(bits.replace(" ", ""), 2)) for bits in memory
    ))
