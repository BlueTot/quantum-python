"""Reusable reversible builder operations and exact adjoints.

A unitary body operates on existing registers. Allocation and observation are
rejected by the builder until private scratch cleanup can be verified.
"""

from collections.abc import Callable
from functools import update_wrapper
from inspect import isasyncgenfunction, iscoroutinefunction, isgeneratorfunction

from .core import Operation, current_builder


class Unitary[**P]:
    """A declared reversible operation, optionally applied in reverse."""

    def __init__(self, function: Callable[P, None], *, inverse: bool = False):
        if not callable(function):
            raise TypeError("unitary requires a callable")
        if any(check(function) for check in (
            isasyncgenfunction, iscoroutinefunction, isgeneratorfunction
        )):
            raise TypeError("unitary requires a synchronous builder function")
        self._function = function
        self._inverse = inverse
        update_wrapper(self, function, updated=())

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> None:
        builder = current_builder()
        with builder.capture_unitary() as operations:
            result = self._function(*args, **kwargs)
            if result is not None:
                raise TypeError("A unitary must return None; it acts on its arguments")
        builder.emit(
            Operation(kind="unitary", body=tuple(operations), inverse=self._inverse)
        )


def unitary[**P](function: Callable[P, None]) -> Unitary[P]:
    """Declare a reversible operation that records into an enclosing program.

    The Python body runs when called during a build, including for an adjoint.
    Known Python arguments may generate operations, but the body must return
    ``None`` and may neither allocate registers nor measure quantum data.
    """
    return Unitary(function)


def adjoint[**P](operation: Unitary[P]) -> Unitary[P]:
    """Return the exact inverse of a declared unitary, retaining global phase.

    Inversion happens during circuit lowering, reversing the recorded operation
    order and every gate. Applying ``adjoint`` twice restores forward execution.
    """
    if not isinstance(operation, Unitary):
        raise TypeError("adjoint requires an operation declared with @unitary")
    return Unitary(operation._function, inverse=not operation._inverse)
