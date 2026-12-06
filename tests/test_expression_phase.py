"""Exact circuit-level contracts for symbolic phase expressions."""

import cmath
from math import pi

import pytest
from qiskit.quantum_info import Operator

import exqueri as xq


def _operator(program):
    return Operator(program.to_qiskit()).data


def _assert_matrix_close(actual, expected):
    for row in range(len(expected)):
        for column in range(len(expected[row])):
            assert actual[row, column] == pytest.approx(expected[row][column])


def test_composed_predicate_phase_marks_only_the_matching_little_endian_label():
    @xq.program
    def marked():
        word = xq.uint(2)
        flag = xq.bit()
        xq.phase(pi * ((word == 1) & ~(flag == 0)))

    actual = _operator(marked.build())
    expected = [1] * 8
    # Wire 0 is the least significant bit: word=1, flag=1 is label 1 + 4.
    expected[5] = -1
    _assert_matrix_close(
        actual,
        [[expected[row] if row == column else 0 for column in range(8)]
         for row in range(8)],
    )


def test_conjunction_reads_overlapping_source_wires():
    @xq.program
    def marked():
        word = xq.uint(2)
        # Both predicates read the same physical wires; composition must not
        # allocate or duplicate those wires.
        xq.phase(pi * ((word == 1) & (word != 0)))

    actual = _operator(marked.build())
    expected = [1, -1, 1, 1]
    for index, angle in enumerate(expected):
        assert actual[index, index] == pytest.approx(angle)


def test_bare_bit_and_constant_angle_are_valid_phase_operands():
    @xq.program
    def marked():
        flag = xq.bit()
        xq.phase(flag)
        xq.phase(0.37)

    actual = _operator(marked.build())
    assert actual[0, 0] == pytest.approx(cmath.exp(1j * 0.37))
    assert actual[1, 1] == pytest.approx(cmath.exp(1j * 1.37))


def test_adjoint_reverses_a_phase_expression_exactly():
    @xq.unitary
    def mark(word):
        alias = word
        xq.phase(0.49 * ((alias == 2) & (word != 0)))

    @xq.program
    def round_trip():
        word = xq.uint(2)
        mark(word)
        xq.adjoint(mark)(word)

    _assert_matrix_close(
        _operator(round_trip.build()),
        [[1 if row == column else 0 for column in range(4)] for row in range(4)],
    )


def test_word_register_is_not_a_boolean_or_real_phase_expression():
    @xq.program
    def invalid():
        word = xq.uint(2)
        xq.phase(word)

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_phase_rejects_non_expression_domains():
    @xq.program
    def invalid():
        xq.phase("not an angle")

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_classical_measurement_cannot_be_used_as_a_quantum_phase_source():
    @xq.program
    def invalid():
        flag = xq.measure(xq.bit())
        xq.phase(flag)

    with pytest.raises(TypeError):
        invalid.build()


def test_saved_predicate_reads_wires_after_alias_update():
    @xq.program
    def flip_then_mark():
        word = xq.uint(2)
        alias = word[0]
        mark = ((word ^ 2) < 2) & ~alias
        xq.x(alias)
        xq.phase(0.71 * mark)

    actual = _operator(flip_then_mark.build())
    for initial in range(4):
        updated = initial ^ 1
        selected = ((updated ^ 2) < 2) and (updated & 1) == 0
        factor = cmath.exp(0.71j) if selected else 1
        for final in range(4):
            assert actual[final, initial] == pytest.approx(factor if final == updated else 0)

