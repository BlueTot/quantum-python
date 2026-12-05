"""Contracts for reusable operations and their exact inverses."""

from math import pi

import pytest
from qiskit.quantum_info import Operator

from qython import core as q
from qython.unitary import adjoint, unitary


def test_unitary_preserves_metadata_and_static_arguments():
    @unitary
    def rotate(target, theta, *, repetitions=1):
        """Rotate a supplied qubit."""
        for _ in range(repetitions):
            q.rx(target, theta)

    @q.program
    def experiment():
        target = q.bit()
        rotate(target, pi / 2, repetitions=2)
        return q.measure(target)

    assert rotate.__name__ == "rotate"
    assert rotate.__doc__ == "Rotate a supplied qubit."
    assert experiment.build().run(shots=8).counts() == {1: 8}


def test_adjoint_reverses_gate_order_and_angles():
    @unitary
    def prepare(target):
        q.h(target)
        q.rx(target, pi / 3)
        q.z(target)

    @q.program
    def experiment():
        target = q.bit()
        prepare(target)
        adjoint(prepare)(target)
        return q.measure(target)

    assert experiment.build().run(shots=16).counts() == {0: 16}


def test_adjoint_preserves_global_phase_exactly():
    @unitary
    def phased(target):
        q.phase(pi / 3)
        q.x(target)

    @q.program
    def forward():
        target = q.bit()
        phased(target)

    @q.program
    def backward():
        target = q.bit()
        adjoint(phased)(target)

    original = Operator(forward.build().to_qiskit()).data
    inverse = Operator(backward.build().to_qiskit()).data
    assert inverse == pytest.approx(original.conjugate().T)


def test_nested_unitaries_and_double_adjoint():
    @unitary
    def flip(target):
        q.x(target)

    @unitary
    def outer(target):
        q.h(target)
        flip(target)

    @q.program
    def experiment():
        target = q.bit()
        adjoint(adjoint(outer))(target)
        adjoint(outer)(target)
        return q.measure(target)

    assert experiment.build().run(shots=8).counts() == {0: 8}


@pytest.mark.parametrize("effect", [lambda target: q.measure(target), lambda target: q.bit()])
def test_unitary_rejects_irreversible_effects(effect):
    operation = unitary(effect)

    @q.program
    def experiment():
        target = q.bit()
        operation(target)

    with pytest.raises((TypeError, ValueError, RuntimeError)):
        experiment.build()


def test_failed_unitary_discards_partial_recording():
    @unitary
    def invalid(target):
        q.x(target)
        return 123

    @q.program
    def experiment():
        target = q.bit()
        with pytest.raises(TypeError, match="return"):
            invalid(target)
        return q.measure(target)

    assert experiment.build().run(shots=8).counts() == {0: 8}


def test_unitary_restores_capture_after_body_exception():
    @unitary
    def invalid(target):
        q.x(target)
        raise LookupError("body failed")

    @q.program
    def experiment():
        target = q.bit()
        with pytest.raises(LookupError, match="body failed"):
            invalid(target)
        q.x(target)
        return q.measure(target)

    assert experiment.build().run(shots=8).counts() == {1: 8}


def test_unitary_requires_active_build():
    @unitary
    def empty():
        pass

    with pytest.raises((ValueError, RuntimeError)):
        empty()


def test_adjoint_rejects_undeclared_callable():
    with pytest.raises(TypeError, match="unitary"):
        adjoint(lambda: None)


def test_unitary_rejects_noncallable():
    with pytest.raises(TypeError, match="callable"):
        unitary(123)


def test_unitary_rejects_async_function_without_running_it():
    async def asynchronous(target):
        q.x(target)

    with pytest.raises(TypeError, match="synchronous"):
        unitary(asynchronous)


def test_unitary_rejects_generator_function_without_running_it():
    def generator(target):
        q.x(target)
        yield target

    with pytest.raises(TypeError, match="synchronous"):
        unitary(generator)


def test_unitary_rejects_async_generator_function():
    async def generator(target):
        q.x(target)
        yield target

    with pytest.raises(TypeError, match="synchronous"):
        unitary(generator)
