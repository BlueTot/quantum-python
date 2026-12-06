"""Contracts for composing shot-classical expressions in program outputs."""

import pytest

import exqueri as xq


def test_classical_composition_is_decoded_per_shot_and_stays_correlated():
    @xq.program
    def read_twice():
        bit = xq.bit()
        xq.h(bit)
        first = xq.measure(bit)
        second = xq.measure(bit)
        return first, second, first ^ second, first & second

    result = read_twice.build().run(shots=128, seed=4)
    for first, second, xor, both in result.samples():
        assert first == second
        assert xor is False
        assert both is bool(first)
    assert sum(result.counts().values()) == 128


def test_reflected_bitwise_operators_and_width_are_preserved():
    @xq.program
    def read_words():
        word = xq.uint(3, init=5)
        value = xq.measure(word)
        return (
            value ^ 2,
            2 ^ value,
            value & 6,
            6 & value,
        )

    result = read_words.build().run(shots=8)
    assert result.counts() == {(7, 7, 4, 4): 8}


def test_boolean_classical_expression_differs_from_direct_integer_output():
    @xq.program
    def read_bit():
        bit = xq.bit(init=1)
        value = xq.measure(bit)
        return value == 1, value

    result = read_bit.build().run(shots=4)
    assert result.counts() == {(True, 1): 4}
    sample = result.samples()[0]
    assert type(sample[0]) is bool
    assert type(sample[1]) is int


def test_width_one_unsigned_bitwise_output_remains_an_integer():
    @xq.program
    def read_word():
        word = xq.uint(1, init=1)
        value = xq.measure(word)
        return value ^ 1

    sample = read_word.build().run(shots=1).samples()[0]
    assert sample == 0
    assert type(sample) is int


def test_nested_classical_outputs_retain_shape_and_repeated_handles():
    @xq.program
    def nested():
        word = xq.uint(2, init=2)
        value = xq.measure(word)
        return (value == 2, (value ^ 1, value & 1))

    assert nested.build().run(shots=4).counts() == {(True, (3, 0)): 4}


def test_classical_word_comparisons_use_both_operands_from_the_current_shot():
    @xq.program
    def sample():
        a, b = xq.uint(2), xq.uint(2)
        xq.h(a)
        xq.h(b)
        left, right = xq.measure(a), xq.measure(b)
        masked = (left ^ right) & 2
        return left, right, masked, ~(masked < 2)

    for left, right, masked, selected in sample.build().run(shots=64, seed=31).samples():
        assert type(masked) is int
        assert masked == ((left ^ right) & 2)
        assert selected is (masked >= 2)


def test_returning_a_quantum_expression_is_rejected():
    @xq.program
    def invalid():
        word = xq.uint(2)
        return word == 0

    with pytest.raises(TypeError, match="measurement|output|classical"):
        invalid.build()


def test_returning_a_foreign_classical_expression_is_rejected():
    @xq.program
    def source():
        return xq.measure(xq.bit())

    foreign = source.build().output

    @xq.program
    def invalid():
        return foreign ^ 1

    with pytest.raises((TypeError, ValueError), match="program|output|foreign"):
        invalid.build()
