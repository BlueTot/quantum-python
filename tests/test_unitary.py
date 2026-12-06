"""Contracts for reusable operations and their exact inverses."""

from math import pi

import pytest
from qiskit.quantum_info import Operator

import exqueri as xq


def test_unitary_preserves_metadata_and_static_arguments():
    @xq.unitary
    def rotate(target, theta, *, repetitions=1):
        """Rotate a supplied qubit."""
        for _ in range(repetitions):
            xq.rx(target, theta)

    @xq.program
    def experiment():
        target = xq.bit()
        rotate(target, pi / 2, repetitions=2)
        return xq.measure(target)

    assert rotate.__name__ == "rotate"
    assert rotate.__doc__ == "Rotate a supplied qubit."
    assert experiment.build().run(shots=8).counts() == {1: 8}


def test_adjoint_reverses_gate_order_and_angles():
    @xq.unitary
    def prepare(target):
        xq.h(target)
        xq.rx(target, pi / 3)
        xq.z(target)

    @xq.program
    def experiment():
        target = xq.bit()
        prepare(target)
        xq.adjoint(prepare)(target)
        return xq.measure(target)

    assert experiment.build().run(shots=16).counts() == {0: 16}


def test_adjoint_preserves_global_phase_exactly():
    @xq.unitary
    def phased(target):
        xq.phase(pi / 3)
        xq.x(target)

    @xq.program
    def forward():
        target = xq.bit()
        phased(target)

    @xq.program
    def backward():
        target = xq.bit()
        xq.adjoint(phased)(target)

    original = Operator(forward.build().to_qiskit()).data
    inverse = Operator(backward.build().to_qiskit()).data
    assert inverse == pytest.approx(original.conjugate().T)


def test_nested_unitaries_and_double_adjoint():
    @xq.unitary
    def flip(target):
        xq.x(target)

    @xq.unitary
    def outer(target):
        xq.h(target)
        flip(target)

    @xq.program
    def experiment():
        target = xq.bit()
        xq.adjoint(xq.adjoint(outer))(target)
        xq.adjoint(outer)(target)
        return xq.measure(target)

    assert experiment.build().run(shots=8).counts() == {0: 8}


@pytest.mark.parametrize("effect", [lambda target: xq.measure(target), lambda target: xq.bit()])
def test_unitary_rejects_irreversible_effects(effect):
    operation = xq.unitary(effect)

    @xq.program
    def experiment():
        target = xq.bit()
        operation(target)

    with pytest.raises((TypeError, ValueError, RuntimeError)):
        experiment.build()


def test_failed_unitary_discards_partial_recording():
    @xq.unitary
    def invalid(target):
        xq.x(target)
        return 123

    @xq.program
    def experiment():
        target = xq.bit()
        with pytest.raises(TypeError, match="return"):
            invalid(target)
        return xq.measure(target)

    assert experiment.build().run(shots=8).counts() == {0: 8}


def test_unitary_restores_capture_after_body_exception():
    @xq.unitary
    def invalid(target):
        xq.x(target)
        raise LookupError("body failed")

    @xq.program
    def experiment():
        target = xq.bit()
        with pytest.raises(LookupError, match="body failed"):
            invalid(target)
        xq.x(target)
        return xq.measure(target)

    assert experiment.build().run(shots=8).counts() == {1: 8}


def test_unitary_requires_active_build():
    @xq.unitary
    def empty():
        pass

    with pytest.raises((ValueError, RuntimeError)):
        empty()


def test_adjoint_rejects_undeclared_callable():
    with pytest.raises(TypeError, match="unitary"):
        xq.adjoint(lambda: None)


def test_unitary_rejects_noncallable():
    with pytest.raises(TypeError, match="callable"):
        xq.unitary(123)


def test_unitary_rejects_async_function_without_running_it():
    async def asynchronous(target):
        xq.x(target)

    with pytest.raises(TypeError, match="synchronous"):
        xq.unitary(asynchronous)


def test_unitary_rejects_generator_function_without_running_it():
    def generator(target):
        xq.x(target)
        yield target

    with pytest.raises(TypeError, match="synchronous"):
        xq.unitary(generator)


def test_unitary_rejects_async_generator_function():
    async def generator(target):
        xq.x(target)
        yield target

    with pytest.raises(TypeError, match="synchronous"):
        xq.unitary(generator)
