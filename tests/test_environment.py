"""Smoke tests for the installed package and local Qiskit execution."""

from importlib.metadata import distribution

from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

import exqueri as xq


def test_exqueri_is_installed():
    assert xq.__file__ is not None
    assert distribution("exqueri").metadata["Name"] == "exqueri"


def test_aer_runs_a_measured_circuit():
    shots = 32
    circuit = QuantumCircuit(1, 1)
    circuit.x(0)
    circuit.measure(0, 0)

    simulator = AerSimulator(method="statevector")
    compiled = transpile(circuit, simulator, seed_transpiler=0)
    result = simulator.run(
        compiled, shots=shots, memory=True, seed_simulator=0
    ).result()

    assert result.success
    assert result.get_counts(compiled) == {"1": shots}
    assert result.get_memory(compiled) == ["1"] * shots
