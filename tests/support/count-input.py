"""Test shell: counts the bytes it receives until input pauses for 1.5 s."""
import select, sys, tty

tty.setraw(0)
n = 0
while select.select([0], [], [], 1.5 if n else 30)[0]:
    n += len(sys.stdin.buffer.raw.read(65536))
sys.stdout.write(f"GOT {n}\r\n")
sys.stdout.flush()
select.select([], [], [], 30)
