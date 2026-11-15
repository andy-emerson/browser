"""Test shell: says READY once it reads raw input, then counts the bytes
it receives until a Ctrl-D (EOT, 0x04),
and prints their count and SHA-256 (the Ctrl-D left out). The harness
types the Ctrl-D after the paste it measures: it arrives after the paste,
in order, so no pause has to be timed to know the paste is over. Then it
waits, without a clock, until its terminal ends it."""
import hashlib, signal, sys, tty

tty.setraw(0)
sys.stdout.write("READY\r\n")  # reading, raw: the harness pastes once it shows
sys.stdout.flush()
got = bytearray()
while b"\x04" not in got:
    chunk = sys.stdin.buffer.raw.read(65536)
    if not chunk:
        break
    got += chunk
got = got.split(b"\x04", 1)[0]
sys.stdout.write(f"GOT {len(got)} {hashlib.sha256(got).hexdigest()}\r\n")
sys.stdout.flush()
signal.pause()
