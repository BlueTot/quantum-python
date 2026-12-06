"""Search four items with one Grover iteration on the ideal simulator.

Run from the repository root with: uv run --locked python examples/grover_four.py
"""

from math import pi

import exqueri as xq


@xq.program
def grover_four(marked):
    x = xq.uint(2)
    xq.h(x)
    xq.phase(pi * (x == marked))
    xq.h(x)
    xq.phase(pi * (x != 0))
    xq.h(x)
    return xq.measure(x)


if __name__ == "__main__":
    circuit = grover_four.build(2)
    print(circuit.run(shots=100, backend="ideal").counts())
