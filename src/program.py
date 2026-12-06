import qpl.exqueri as xq

x = xq.qsv(3, 0)
x.h()

y = xq.qsv(3, 0)
z = xq.qconst(3, 6)

@xq.auto_execute
@xq.parallelize(x.states)
def process_item(state):
    with xq.qif(state == z):
        y.store(state)
    return

n = xq.measure(y)
print(n)
xq.printqc()
print(xq.qmemcount())
