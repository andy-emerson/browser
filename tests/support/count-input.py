"""Test shell: counts the bytes it receives until input pauses for 1.5 s,
and prints their count and SHA-256."""
import hashlib, select, sys, tty

tty.setraw(0)
got = bytearray()
while select.select([0], [], [], 1.5 if got else 30)[0]:
    got += sys.stdin.buffer.raw.read(65536)
sys.stdout.write(f"GOT {len(got)} {hashlib.sha256(got).hexdigest()}\r\n")
sys.stdout.flush()
select.select([], [], [], 30)
