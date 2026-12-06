"""Acceptance tests using only the documented public API."""

from math import pi
import os
from pathlib import Path
import subprocess
import sys

import pytest

import exqueri as xq


def test_demo_runs_with_windows_console_encoding():
    demo = Path(__file__).resolve().parents[1] / "examples" / "grover_four.py"
    completed = subprocess.run(
        [sys.executable, str(demo)], capture_output=True, text=True,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "{2: 100}"


@pytest.mark.parametrize("marked", range(4))
def test_documented_grover_program(marked):
    @xq.program
    def grover_four(marked):
        x = xq.uint(2)
        xq.h(x)
        xq.phase(pi * (x == marked))
        xq.h(x)
        xq.phase(pi * (x != 0))
        xq.h(x)
        return xq.measure(x)

    circuit = grover_four.build(marked)
    result = circuit.run(shots=100, backend="ideal")

    assert result.counts() == {marked: 100}
    assert result.samples() == [marked] * 100


def test_public_unitary_and_adjoint_preserve_parameters():
    @xq.unitary
    def prepare(bit, *, theta):
        xq.h(bit)
        xq.rx(bit, theta)
        xq.phase(theta)

    @xq.program
    def round_trip():
        bit = xq.bit()
        prepare(bit, theta=0.37)
        xq.adjoint(prepare)(bit, theta=0.37)
        return xq.measure(bit)

    assert round_trip.build().run(shots=16).counts() == {0: 16}


def test_measurements_in_returned_tuple_belong_to_same_shot():
    @xq.program
    def repeated_readout():
        bit = xq.bit()
        xq.h(bit)
        return xq.measure(bit), xq.measure(bit)

    result = repeated_readout.build().run(shots=128, seed=21)
    assert set(result.counts()) == {(0, 0), (1, 1)}
    assert sum(result.counts().values()) == 128
