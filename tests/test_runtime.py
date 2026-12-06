"""Execution contracts, independent of the Python builder implementation."""

from math import cos, pi, sin

import pytest
from qiskit.quantum_info import Statevector

from exqueri.core import BuiltProgram, Measurement, Operation, Predicate, Register
from exqueri.runtime import run, to_qiskit


def basis_program():
    owner = object()
    word = Measurement(owner, (0, 1, 2))
    return BuiltProgram(
        3, 3,
        (Operation("x", (1,)), Operation("x", (2,)),
         Operation("measure", (0, 1, 2), (0, 1, 2))),
        word,
    )


def test_basis_state_is_decoded_as_a_little_endian_integer():
    result = run(basis_program(), shots=16)
    assert result.samples() == [6] * 16
    assert result.counts() == {6: 16}


def test_nested_outputs_preserve_order_and_repeated_handles():
    owner = object()
    a, b = Measurement(owner, (0, 1)), Measurement(owner, (2,))
    program = BuiltProgram(
        3, 3,
        (Operation("x", (1,)), Operation("x", (2,)),
         Operation("measure", (0, 1, 2), (0, 1, 2))),
        (b, (a, b)),
    )
    assert run(program, shots=4).counts() == {(1, (2, 1)): 4}


def test_measurements_from_each_shot_remain_correlated():
    owner = object()
    program = BuiltProgram(
        1, 2,
        (Operation("h", (0,)), Operation("measure", (0,), (0,)),
         Operation("measure", (0,), (1,))),
        (Measurement(owner, (0,)), Measurement(owner, (1,))),
    )
    result = run(program, shots=64, seed=7)
    assert len(result.samples()) == 64
    assert all(first == second for first, second in result.samples())
    assert set(result.counts()) <= {(0, 0), (1, 1)}
    assert sum(result.counts().values()) == 64


def test_results_and_exports_are_defensive_copies():
    program = basis_program()
    result = run(program, shots=4)
    result.samples().clear()
    result.counts().clear()
    exported = to_qiskit(program)
    exported.data.clear()
    assert result.counts() == {6: 4}
    assert result.samples() == [6] * 4
    assert len(to_qiskit(program).data) == 5
    assert run(program, shots=3).counts() == {6: 3}


@pytest.mark.parametrize("shots", [0, -1, True, 1.5, "2", None])
def test_invalid_shot_counts_are_rejected(shots):
    with pytest.raises((TypeError, ValueError), match="shots"):
        run(basis_program(), shots=shots)


@pytest.mark.parametrize("seed", [-1, True, 1.5, "2"])
def test_invalid_seeds_are_rejected(seed):
    with pytest.raises((TypeError, ValueError), match="seed"):
        run(basis_program(), seed=seed)


def test_unknown_backends_are_rejected():
    with pytest.raises(ValueError, match="backend"):
        run(basis_program(), backend="hardware")


@pytest.mark.parametrize("output", [None, (), ((), ())])
def test_programs_without_measurements_return_one_output_per_shot(output):
    program = BuiltProgram(0, 0, (), output)
    result = run(program, shots=3)
    assert result.samples() == [output] * 3
    assert result.counts() == {output: 3}


@pytest.mark.parametrize("width", [1, 2, 3])
@pytest.mark.parametrize("negated", [False, True])
def test_predicate_phase_marks_exact_basis_labels(width, negated):
    wires = tuple(range(width))
    predicate = Predicate(Register(object(), wires), 1, negated)
    program = BuiltProgram(
        width, 0,
        (Operation("h", wires), Operation("phase", angle=pi, predicate=predicate)),
        None,
    )
    actual = Statevector.from_instruction(to_qiskit(program)).data.tolist()
    expected = [
        (-1 if ((value == 1) != negated) else 1) / (2 ** (width / 2))
        for value in range(2**width)
    ]
    assert actual == pytest.approx(expected)


def test_rx_uses_the_declared_rotation_convention():
    program = BuiltProgram(1, 0, (Operation("rx", (0,), angle=0.7),), None)
    actual = Statevector.from_instruction(to_qiskit(program)).data.tolist()
    assert actual == pytest.approx([cos(0.35), -1j * sin(0.35)])


def test_unitary_inverse_preserves_global_phase():
    body = (Operation("h", (0,)), Operation("rx", (0,), angle=0.7),
            Operation("phase", angle=0.4))
    program = BuiltProgram(
        1, 0,
        (Operation("unitary", body=body), Operation("unitary", body=body, inverse=True)),
        None,
    )
    actual = Statevector.from_instruction(to_qiskit(program)).data.tolist()
    assert actual == pytest.approx([1, 0])


def test_unknown_recorded_operations_fail_explicitly():
    program = BuiltProgram(1, 0, (Operation("unsupported", (0,)),), None)
    with pytest.raises(ValueError, match="unsupported"):
        to_qiskit(program)
