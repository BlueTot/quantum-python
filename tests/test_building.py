"""Contracts for recording a program without executing a simulator."""

import pytest

from qython import core as q


def test_build_records_once_and_creates_independent_handles():
    calls = []

    @q.program
    def prepare(value, *, width=3):
        calls.append(value)
        word = q.uint(width, init=value)
        return q.measure(word)

    assert calls == []
    first = prepare.build(6)
    second = prepare.build(1, width=2)
    assert calls == [6, 1]
    assert (first.num_qubits, second.num_qubits) == (3, 2)
    assert first.output.owner is not second.output.owner
    assert [op.wires for op in first.operations if op.kind == 'x'] == [(1,), (2,)]
    assert first.output.clbits == (0, 1, 2)


def test_register_views_and_predicates_are_pure():
    @q.program
    def build():
        word = q.uint(3)
        assert word.width == 3
        assert [bit.wires for bit in word] == [(0,), (1,), (2,)]
        assert word[1].wires == (1,)
        before = len(q.current_builder().operations)
        predicate = word == 6
        assert len(q.current_builder().operations) == before
        q.phase(0.5 * predicate)
        return q.measure(word)

    built = build.build()
    assert built.num_qubits == 3
    assert built.operations[0].predicate.value == 6
    assert built.operations[0].angle == 0.5


@pytest.mark.parametrize('width,value', [(0, 0), (-1, 0), (True, 0), (1.5, 0), (2, -1), (2, 4), (2, 1.5)])
def test_invalid_registers_are_rejected(width, value):
    @q.program
    def invalid():
        q.uint(width, value)

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_nested_output_retains_measurement_identity_and_order():
    @q.program
    def output():
        a, b = q.bit(1), q.uint(2, 2)
        left, right = q.measure(a), q.measure(b)
        return right, (left, right)

    built = output.build()
    assert built.output[0] is built.output[1][1]
    assert built.output[0].clbits == (1, 2)
    assert built.output[1][0].clbits == (0,)


def test_quantum_and_classical_handles_cannot_be_python_conditions():
    @q.program
    def invalid():
        bit = q.bit()
        for value in (bit, bit == 0, 0.5 * (bit == 0), q.measure(bit)):
            with pytest.raises(TypeError, match='Python'):
                bool(value)

    invalid.build()


def test_context_is_restored_after_builder_exception():
    @q.program
    def invalid():
        q.bit()
        raise RuntimeError('builder failure')

    with pytest.raises(RuntimeError, match='builder failure'):
        invalid.build()
    with pytest.raises(RuntimeError, match='program'):
        q.bit()

    @q.program
    def valid():
        return q.measure(q.bit())

    assert valid.build().num_qubits == 1


def test_foreign_handles_and_invalid_return_values_are_rejected():
    handles = []

    @q.program
    def first():
        bit = q.bit()
        handles.append(bit)
        return q.measure(bit)

    output = first.build().output
    for action in (lambda: q.h(handles[0]), lambda: output, lambda: 1, lambda: [output]):
        with pytest.raises((TypeError, ValueError), match='program|return|output'):
            q.program(action).build()


def test_terminal_measurement_rejects_later_gates_and_allocation():
    @q.program
    def invalid(action):
        bit = q.bit()
        q.measure(bit)
        action(bit)

    for action in (q.h, q.x, lambda _: q.bit(), lambda _: q.phase(0.1)):
        with pytest.raises(ValueError, match='terminal'):
            invalid.build(action)


def test_unitary_capture_is_transactional_and_restricts_effects():
    @q.program
    def capture():
        bit = q.bit()
        builder = q.current_builder()
        with pytest.raises(RuntimeError, match='abort'):
            with builder.capture_unitary():
                q.x(bit)
                raise RuntimeError('abort')
        assert builder.operations == []
        with builder.capture_unitary() as body:
            q.h(bit)
            with pytest.raises(ValueError, match='unitary'):
                q.measure(bit)
            with pytest.raises(ValueError, match='unitary'):
                q.bit()
        assert len(body) == 1
        assert builder.operations == []
        return q.measure(bit)

    capture.build()


def test_bad_indices_angles_and_comparisons_are_rejected():
    @q.program
    def invalid():
        word = q.uint(2)
        for index in (-1, 2, True, 0.5):
            with pytest.raises((IndexError, TypeError)):
                word[index]
        for value in (-1, 4, 0.5):
            with pytest.raises((TypeError, ValueError)):
                word == value
        for value in (float('inf'), float('nan'), 'theta'):
            with pytest.raises((TypeError, ValueError)):
                q.phase(value)
        with pytest.raises(ValueError, match='one'):
            q.x(word)

    invalid.build()
