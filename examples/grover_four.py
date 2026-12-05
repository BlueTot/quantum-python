"""Search four items with one Grover iteration on the ideal simulator.

Run from the repository root with: uv run --locked python examples/grover_four.py
"""

from math import pi

import qython as q


@q.program
def grover_four(marked):
    x = q.uint(2)
    q.h(x)
    q.phase(pi * (x == marked))
    q.h(x)
    q.phase(pi * (x != 0))
    q.h(x)
    return q.measure(x)


if __name__ == "__main__":
    circuit = grover_four.build(2)
    print(circuit.to_qiskit().draw(output="text"))
    print(circuit.run(shots=100, backend="ideal").counts())
