from math import pi

import exqueri as xq


@xq.program
def grover_eight(marked):
    x = xq.uint(3)
    xq.h(x)

    for _ in range(2):
        xq.phase(pi * (x == marked))  # Flip the phase of the marked state.
        xq.h(x)
        xq.phase(pi * (x != 0))       # Together with the H gates, amplify it.
        xq.h(x)

    return xq.measure(x)


if __name__ == "__main__":
    circuit = grover_eight.build(6)
    print(circuit.to_qiskit().draw(output="text"))
    print(circuit.run(shots=1000, backend="ideal", seed=42).counts())
