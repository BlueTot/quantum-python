"""Contracts for recording a program without executing a simulator."""

import pytest

import exqueri as xq
from exqueri.core import current_builder


def test_build_records_once_and_creates_independent_handles():
    calls = []

    @xq.program
    def prepare(value, *, width=3):
        calls.append(value)
        word = xq.uint(width, init=value)
        return xq.measure(word)

    assert calls == []
    first = prepare.build(6)
    second = prepare.build(1, width=2)
    assert calls == [6, 1]
    assert (first.num_qubits, second.num_qubits) == (3, 2)
    assert first.output.owner is not second.output.owner
    assert [op.wires for op in first.operations if op.kind == 'x'] == [(1,), (2,)]
    assert first.output.clbits == (0, 1, 2)


def test_register_views_and_predicates_are_pure():
    @xq.program
    def build():
        word = xq.uint(3)
        assert word.width == 3
        assert [bit.wires for bit in word] == [(0,), (1,), (2,)]
        assert word[1].wires == (1,)
        before = len(current_builder().operations)
        predicate = word == 6
        assert len(current_builder().operations) == before
        xq.phase(0.5 * predicate)
        return xq.measure(word)

    built = build.build()
    assert built.num_qubits == 3
    assert built.operations[0].predicate.value == 6
    assert built.operations[0].angle == 0.5


@pytest.mark.parametrize('width,value', [(0, 0), (-1, 0), (True, 0), (1.5, 0), (2, -1), (2, 4), (2, 1.5)])
def test_invalid_registers_are_rejected(width, value):
    @xq.program
    def invalid():
        xq.uint(width, value)

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_nested_output_retains_measurement_identity_and_order():
    @xq.program
    def output():
        a, b = xq.bit(1), xq.uint(2, 2)
        left, right = xq.measure(a), xq.measure(b)
        return right, (left, right)

    built = output.build()
    assert built.output[0] is built.output[1][1]
    assert built.output[0].clbits == (1, 2)
    assert built.output[1][0].clbits == (0,)


def test_quantum_and_classical_handles_cannot_be_python_conditions():
    @xq.program
    def invalid():
        bit = xq.bit()
        for value in (bit, bit == 0, 0.5 * (bit == 0), xq.measure(bit)):
            with pytest.raises(TypeError, match='Python'):
                bool(value)

    invalid.build()


def test_context_is_restored_after_builder_exception():
    @xq.program
    def invalid():
        xq.bit()
        raise RuntimeError('builder failure')

    with pytest.raises(RuntimeError, match='builder failure'):
        invalid.build()
    with pytest.raises(RuntimeError, match='program'):
        xq.bit()

    @xq.program
    def valid():
        return xq.measure(xq.bit())

    assert valid.build().num_qubits == 1


def test_foreign_handles_and_invalid_return_values_are_rejected():
    handles = []

    @xq.program
    def first():
        bit = xq.bit()
        handles.append(bit)
        return xq.measure(bit)

    output = first.build().output
    for action in (lambda: xq.h(handles[0]), lambda: output, lambda: 1, lambda: [output]):
        with pytest.raises((TypeError, ValueError), match='program|return|output'):
            xq.program(action).build()


def test_terminal_measurement_rejects_later_gates_and_allocation():
    @xq.program
    def invalid(action):
        bit = xq.bit()
        xq.measure(bit)
        action(bit)

    for action in (xq.h, xq.x, lambda _: xq.bit(), lambda _: xq.phase(0.1)):
        with pytest.raises(ValueError, match='terminal'):
            invalid.build(action)


def test_unitary_capture_is_transactional_and_restricts_effects():
    @xq.program
    def capture():
        bit = xq.bit()
        builder = current_builder()
        with pytest.raises(RuntimeError, match='abort'):
            with builder.capture_unitary():
                xq.x(bit)
                raise RuntimeError('abort')
        assert builder.operations == []
        with builder.capture_unitary() as body:
            xq.h(bit)
            with pytest.raises(ValueError, match='unitary'):
                xq.measure(bit)
            with pytest.raises(ValueError, match='unitary'):
                xq.bit()
        assert len(body) == 1
        assert builder.operations == []
        return xq.measure(bit)

    capture.build()


def test_bad_indices_angles_and_comparisons_are_rejected():
    @xq.program
    def invalid():
        word = xq.uint(2)
        for index in (-1, 2, True, 0.5):
            with pytest.raises((IndexError, TypeError)):
                word[index]
        for value in (-1, 4, 0.5):
            with pytest.raises((TypeError, ValueError)):
                word == value
        for value in (float('inf'), float('nan'), 'theta'):
            with pytest.raises((TypeError, ValueError)):
                xq.phase(value)
        with pytest.raises(ValueError, match='one'):
            xq.x(word)

    invalid.build()
