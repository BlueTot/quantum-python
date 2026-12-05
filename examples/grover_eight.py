from math import pi

import qython as q


@q.program
def grover_eight(marked):
    x = q.uint(3)
    q.h(x)

    for _ in range(2):
        q.phase(pi * (x == marked))  # Flip the phase of the marked state.
        q.h(x)
        q.phase(pi * (x != 0))       # Together with the H gates, amplify it.
        q.h(x)

    return q.measure(x)


if __name__ == "__main__":
    circuit = grover_eight.build(6)
    print(circuit.to_qiskit().draw(output="text"))
    print(circuit.run(shots=1000, backend="ideal", seed=42).counts())
