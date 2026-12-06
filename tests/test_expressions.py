"""Construction contracts for typed register expressions."""

import pytest

import exqueri as xq


def test_bit_and_one_bit_views_accept_boolean_and_fitting_integer_literals():
    @xq.program
    def build():
        flag = xq.bit()
        word = xq.uint(2)
        low = word[0]

        # Boolean registers accept Boolean literals; the 0/1 integer spelling
        # is also useful when translating ordinary classical code.
        for expression in (flag == True, flag == False, flag == 0, flag == 1):  # noqa: E712
            xq.phase(0.1 * expression)
        for expression in (low == True, low == False, low == 0, low == 1):  # noqa: E712
            xq.phase(0.1 * expression)

        # A two-bit unsigned register accepts fitting integer constants.
        for value in (0, 1, 2, 3):
            xq.phase(0.1 * (word == value))
        return xq.measure(word)

    built = build.build()
    assert [operation.kind for operation in built.operations].count("phase") == 12


def test_register_expression_construction_is_pure_and_truth_is_deferred():
    @xq.program
    def build():
        word = xq.uint(2)
        bit = xq.bit()
        equality = word == 2
        inequality = word != 0
        # A pure XOR expression is valid even when both operands alias; only
        # an in-place update forbids an overlapping target/source.
        bitwise = word ^ word

        for value in (word, bit, equality, inequality, bitwise):
            with pytest.raises(TypeError, match="Python|condition|truth"):
                bool(value)
        xq.phase(0.25 * equality)
        return xq.measure(word)

    built = build.build()
    assert [operation.kind for operation in built.operations] == ["phase", "measure"]
    assert (built.num_qubits, built.num_clbits) == (3, 2)


def test_unsupported_augmented_updates_raise_before_rebinding():
    @xq.program
    def build():
        target = xq.uint(2)
        source = xq.uint(2)
        with pytest.raises((TypeError, ValueError)):
            target ^= source
        with pytest.raises((TypeError, ValueError)):
            target &= source
        with pytest.raises((TypeError, ValueError)):
            target += 1
        with pytest.raises((TypeError, ValueError)):
            target -= source

    build.build()


@pytest.mark.parametrize(
    "action",
    [
        lambda word: word == -1,
        lambda word: word == 4,
        lambda word: word ^ xq.bit(),
        lambda word: word ^ xq.uint(1),
        lambda word: word[0] ^ xq.uint(1),
        lambda word: ~word,
        lambda word: word ^ xq.measure(word),
        lambda word: word == True,
    ],
)
def test_register_expression_validation_rejects_bad_literals_domains_and_widths(action):
    @xq.program
    def invalid():
        word = xq.uint(2)
        action(word)

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_expression_owner_is_checked_when_consumed():
    handles = []

    @xq.program
    def first():
        word = xq.uint(2)
        handles.append(word)
        return xq.measure(word)

    first.build()

    @xq.program
    def second():
        xq.phase(0.5 * (handles[0] == 1))

    with pytest.raises(ValueError, match="another|program|build"):
        second.build()


def test_binary_expression_owner_is_checked():
    foreign = []

    @xq.program
    def first():
        foreign.append(xq.uint(2))
        return None

    first.build()

    @xq.program
    def second():
        local = xq.uint(2)
        local ^ foreign[0]

    with pytest.raises(ValueError, match="another|program|build"):
        second.build()


def test_chained_expression_truth_is_deferred():
    @xq.program
    def build():
        word = xq.uint(2)
        expression = (word == 1) & (word != 0)
        with pytest.raises(TypeError, match="Python|condition|truth"):
            bool(expression)
        with pytest.raises(TypeError, match="Python|condition|truth"):
            word == 1 == 1

    build.build()


def test_boolean_domain_rejects_non_boolean_literals_but_accepts_zero_and_one():
    @xq.program
    def invalid():
        flag = xq.bit()
        xq.phase(0.1 * (flag == 2))

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_uint_one_is_unsigned_and_does_not_accept_boolean_literals():
    @xq.program
    def invalid():
        word = xq.uint(1)
        xq.phase(0.1 * (word == True))  # noqa: E712

    with pytest.raises((TypeError, ValueError)):
        invalid.build()

