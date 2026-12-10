# Unix: the terminal's master side

This is the wrapper's platform code for the terminal (`WHAT.md`, "The four
parts"): the master side of the pseudo-terminal, as the viewer's reader and
writer threads use it (`viewer.md`, "The shell in its pseudo-terminal").
Unlike the rest of the wrapper, this one file is compiled into the library,
not the binary: `viewer.md` declares it as its own submodule, `viewer::unix`,
because the viewer's `Pty` is built on it, and the library can't depend on
the binary. Being in the library also lets its unit tests run with the
viewer's, without a window. Its items are visible to the viewer only.

Each thread has its own handle: a duplicate of the master's file
descriptor. portable-pty offers a writer of its own for the master, but that
writer types a newline and the end-of-input character into the terminal when
it is dropped, and closing must type nothing (D53). Using duplicated
descriptors means portable-pty's writer is never made.

Each handle waits on two things at once: its descriptor, and one end of a
socket pair whose other end `PtyClosing` holds. Dropping `PtyClosing` closes
that end, which wakes both threads, and they end and close their handles.
The waiting is done with `filedescriptor::poll`, portable-pty's own: `poll`
on Linux, and `select` on macOS, whose `poll` doesn't support devices such
as a terminal.

The handles read and write the master as a file, and wait on it and on the
socket by their raw descriptors. `Arc` and `MasterPty` are the viewer's too.

```rust
use std::sync::Arc;
use portable_pty::MasterPty;
use std::fs::File;
use std::io::{Error, ErrorKind, Read, Write};
use std::os::fd::{AsRawFd, BorrowedFd, RawFd};
use std::os::unix::net::UnixStream;

use filedescriptor::{pollfd, Error as FdError, POLLERR, POLLHUP, POLLIN, POLLOUT};
```

`PtyClosing` is what the `Pty` drops to close both handles. It holds the
socket only so that dropping it closes it; nothing reads the field, hence
the `allow`.

```rust
pub(super) struct PtyClosing(#[allow(dead_code)] UnixStream);
```

A `PtyHandle` is one thread's own descriptor on the master, and a shared
reference to the socket end it watches for the close.

```rust
pub(super) struct PtyHandle {
    file: File,
    closing: Arc<UnixStream>,
}
```

Waiting ends in one of two ways: the master is ready, or the terminal has
been closed. When the master is ready it may also report that it has hung
up, which it does once no program has the terminal open any longer; the
reader and writer each decide what a hangup means for them.

```rust
enum PtyReady {
    Master { hung_up: bool },
    Closed,
}
```

`open_pty_handles` makes the two handles on `master`, one for reading and
one for writing, and the `PtyClosing` that closes them.

The descriptor is borrowed, not owned: it belongs to `master`, which stays
open while it is borrowed here, and is only duplicated. Before duplicating,
the descriptor is made non-blocking, so that a thread waits only in `wait`,
where the close can wake it, never in a `read` or `write`. The flag belongs
to the open file the descriptors share, so it applies to the duplicates and
to `master`'s own descriptor alike.

```rust
pub(super) fn open_pty_handles(master: &dyn MasterPty) -> std::io::Result<(PtyHandle, PtyHandle, PtyClosing)> {
    let fd = master.as_raw_fd().ok_or_else(|| Error::other("the terminal has no file descriptor"))?;
    // SAFETY: `fd` is the master's, which stays open while `master` is borrowed.
    let master_fd = unsafe { BorrowedFd::borrow_raw(fd) };
    // SAFETY: fcntl on an open descriptor has no memory-safety requirements.
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags == -1 || libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK) == -1 {
            return Err(Error::last_os_error());
        }
    }
    let (closer, closing) = UnixStream::pair()?;
    let closing = Arc::new(closing);
    let handle = || -> std::io::Result<PtyHandle> {
        Ok(PtyHandle { file: File::from(master_fd.try_clone_to_owned()?), closing: closing.clone() })
    };
    Ok((handle()?, handle()?, PtyClosing(closer)))
}
```

`can_execute` asks the system whether this account may run the file at
`path` (`access` with `X_OK`), for the viewer's `runnable_shell`. A path
with a NUL byte in it can name no file, and can't be run.

```rust
pub(super) fn can_execute(path: &std::path::Path) -> bool {
    use std::os::unix::ffi::OsStrExt;
    let Ok(path) = std::ffi::CString::new(path.as_os_str().as_bytes()) else { return false };
    // SAFETY: `path` is a NUL-terminated string that outlives the call.
    unsafe { libc::access(path.as_ptr(), libc::X_OK) == 0 }
}
```

`own_host_name` asks the system for this machine's name (`gethostname`),
for the viewer's terminal links (`viewer.md`, `terminal_link`): none if
the call fails, the name isn't UTF-8, or it is empty.

```rust
pub fn own_host_name() -> Option<String> {
    let mut buf = [0u8; 256];
    // SAFETY: the buffer is valid for its length, which is what is passed.
    let ok = unsafe { libc::gethostname(buf.as_mut_ptr().cast(), buf.len()) } == 0;
    let end = buf.iter().position(|&b| b == 0)?;
    ok.then(|| String::from_utf8(buf[..end].to_vec()).ok()).flatten().filter(|h| !h.is_empty())
}
```

`wait` blocks, with no timeout, until the master is ready for `events` or
the terminal is closed. The close is checked first, so a busy shell whose
master is always ready can't hold it off. A wait interrupted by a signal is
retried. With no timeout, `poll` returns only once one of the two is ready,
so if the close isn't, the master is. (An invalid descriptor reads as
ready, and its read or write then fails with `EBADF`.)

```rust
impl PtyHandle {
    fn wait(&self, events: libc::c_short) -> std::io::Result<PtyReady> {
        loop {
            let pollfd = |fd: RawFd, events| pollfd { fd, events, revents: 0 };
            let mut fds = [pollfd(self.file.as_raw_fd(), events), pollfd(self.closing.as_raw_fd(), POLLIN)];
            if let Err(e) = filedescriptor::poll(&mut fds, None) {
                let e = match e {
                    FdError::Poll(e) | FdError::Io(e) => e,
                    e => Error::other(e),
                };
                if e.kind() == ErrorKind::Interrupted {
                    continue;
                }
                return Err(e);
            }
            if fds[1].revents != 0 {
                return Ok(PtyReady::Closed);
            }
            return Ok(PtyReady::Master { hung_up: fds[0].revents & (POLLHUP | POLLERR) != 0 });
        }
    }
}
```

`read` returns output, or `Ok(0)` at end-of-file or once the terminal is
closed, which is what ends the reader thread's loop. Two errors also mean
end-of-file here. The master's read fails with `EIO` once the terminal's
programs have all closed it. And a read that would block on a master that
has hung up means there is nothing left to read; on a master that hasn't,
the wait reported it ready with nothing to read yet, and the read waits
again. A read is never interrupted by a signal: the descriptor is
non-blocking (`open_pty_handles`), so `read` returns at once and never
sleeps where a signal could interrupt it, and there is no `EINTR` to
retry. Only the wait can be interrupted, and it retries itself. `write_all` writes all of `data`, waiting for room as often as it
needs to, and fails once the terminal is closed or has hung up, which is
what the writer thread drops a piece of input on. A write that would block
is retried after the next wait; like a read, a write on the non-blocking
descriptor is never interrupted.

```rust
impl PtyHandle {
    pub(super) fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        loop {
            let hung_up = match self.wait(POLLIN)? {
                PtyReady::Closed => return Ok(0),
                PtyReady::Master { hung_up } => hung_up,
            };
            match self.file.read(buf) {
                Ok(n) => return Ok(n),
                Err(e) if e.raw_os_error() == Some(libc::EIO) => return Ok(0),
                Err(e) if e.kind() == ErrorKind::WouldBlock => {
                    if hung_up {
                        return Ok(0);
                    }
                }
                Err(e) => return Err(e),
            }
        }
    }

    pub(super) fn write_all(&mut self, mut data: &[u8]) -> std::io::Result<()> {
        while !data.is_empty() {
            match self.wait(POLLOUT)? {
                PtyReady::Closed => return Err(Error::other("the terminal is closed")),
                PtyReady::Master { hung_up: true } => return Err(Error::other("the terminal is hung up")),
                PtyReady::Master { hung_up: false } => {}
            }
            match self.file.write(data) {
                Ok(0) => return Err(ErrorKind::WriteZero.into()),
                Ok(n) => data = &data[n..],
                Err(e) if e.kind() == ErrorKind::WouldBlock => {}
                Err(e) => return Err(e),
            }
        }
        Ok(())
    }
}
```
