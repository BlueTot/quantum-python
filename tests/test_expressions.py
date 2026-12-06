"""Construction contracts for typed register expressions."""

import pytest

import qython as q


def test_bit_and_one_bit_views_accept_boolean_and_fitting_integer_literals():
    @q.program
    def build():
        flag = q.bit()
        word = q.uint(2)
        low = word[0]

        # Boolean registers accept Boolean literals; the 0/1 integer spelling
        # is also useful when translating ordinary classical code.
        for expression in (flag == True, flag == False, flag == 0, flag == 1):  # noqa: E712
            q.phase(0.1 * expression)
        for expression in (low == True, low == False, low == 0, low == 1):  # noqa: E712
            q.phase(0.1 * expression)

        # A two-bit unsigned register accepts fitting integer constants.
        for value in (0, 1, 2, 3):
            q.phase(0.1 * (word == value))
        return q.measure(word)

    built = build.build()
    assert [operation.kind for operation in built.operations].count("phase") == 12


def test_register_expression_construction_is_pure_and_truth_is_deferred():
    @q.program
    def build():
        word = q.uint(2)
        bit = q.bit()
        equality = word == 2
        inequality = word != 0
        # A pure XOR expression is valid even when both operands alias; only
        # an in-place update forbids an overlapping target/source.
        bitwise = word ^ word

        for value in (word, bit, equality, inequality, bitwise):
            with pytest.raises(TypeError, match="Python|condition|truth"):
                bool(value)
        q.phase(0.25 * equality)
        return q.measure(word)

    built = build.build()
    assert [operation.kind for operation in built.operations] == ["phase", "measure"]
    assert (built.num_qubits, built.num_clbits) == (3, 2)


def test_unsupported_augmented_updates_raise_before_rebinding():
    @q.program
    def build():
        target = q.uint(2)
        source = q.uint(2)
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
        lambda word: word ^ q.bit(),
        lambda word: word ^ q.uint(1),
        lambda word: word[0] ^ q.uint(1),
        lambda word: ~word,
        lambda word: word ^ q.measure(word),
        lambda word: word == True,
    ],
)
def test_register_expression_validation_rejects_bad_literals_domains_and_widths(action):
    @q.program
    def invalid():
        word = q.uint(2)
        action(word)

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_expression_owner_is_checked_when_consumed():
    handles = []

    @q.program
    def first():
        word = q.uint(2)
        handles.append(word)
        return q.measure(word)

    first.build()

    @q.program
    def second():
        q.phase(0.5 * (handles[0] == 1))

    with pytest.raises(ValueError, match="another|program|build"):
        second.build()


def test_binary_expression_owner_is_checked():
    foreign = []

    @q.program
    def first():
        foreign.append(q.uint(2))
        return None

    first.build()

    @q.program
    def second():
        local = q.uint(2)
        local ^ foreign[0]

    with pytest.raises(ValueError, match="another|program|build"):
        second.build()


def test_chained_expression_truth_is_deferred():
    @q.program
    def build():
        word = q.uint(2)
        expression = (word == 1) & (word != 0)
        with pytest.raises(TypeError, match="Python|condition|truth"):
            bool(expression)
        with pytest.raises(TypeError, match="Python|condition|truth"):
            word == 1 == 1

    build.build()


def test_boolean_domain_rejects_non_boolean_literals_but_accepts_zero_and_one():
    @q.program
    def invalid():
        flag = q.bit()
        q.phase(0.1 * (flag == 2))

    with pytest.raises((TypeError, ValueError)):
        invalid.build()


def test_uint_one_is_unsigned_and_does_not_accept_boolean_literals():
    @q.program
    def invalid():
        word = q.uint(1)
        q.phase(0.1 * (word == True))  # noqa: E712

    with pytest.raises((TypeError, ValueError)):
        invalid.build()

