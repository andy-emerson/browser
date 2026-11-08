# Pty: a shell in a pseudo-terminal

A terminal entry runs a shell in a pseudo-terminal (D11). This module starts
the shell, carries its output to the browser and the user's input to it, and
closes the terminal when the entry stops. It uses portable-pty to open the
pseudo-terminal and start the shell, and handles the terminal's master side
itself. `main.rs` owns one `Pty` per running terminal entry, forwards its
output to the terminal view, and passes the view's keystrokes, size changes
and acknowledgements back.

Each terminal has three threads of its own, so that nothing the shell does
can block the browser's thread, which only queues input, resizes and
acknowledges:

- **A reader** reads the shell's output and hands it to a callback. It pauses
  once `MAX_IN_FLIGHT` bytes have been sent and not yet acknowledged as drawn
  by the view, so a program printing without end can't flood the browser,
  and keystrokes such as Ctrl-C are never queued behind a backlog of output.
- **A writer** writes the user's input. It has its own thread so that a
  program that isn't reading its input never blocks the browser.
- **A waiter** waits for the shell to end and reports how it ended.

**Closing (D53).** Dropping a `Pty` closes the terminal, as closing a desktop
terminal's window does, and the browser sends no signal of its own. Every
handle the browser holds on the terminal's master side is closed: the reader
and writer threads are woken and close theirs, and the master's own handle is
closed with the `Pty`. The operating system then hangs the terminal up: the
shell, which leads the terminal's session, gets the hangup signal and, unless
it ignores hangup, passes it on to its jobs. A program that is still running
sees the terminal closed (its reads end and its writes fail), and each
program can tidy up before it ends. Nothing is killed, so a program that
ignores hangup, or that the user detached, keeps running. Closing never
types anything into the terminal and signals nothing.

```rust
use std::sync::mpsc;
use std::sync::{Arc, Condvar, Mutex};

use portable_pty::{native_pty_system, CommandBuilder, ExitStatus, MasterPty, PtySize};
```

The tests use `Duration` through their `use super::*;`, so it is imported here
for test builds only, where the rest of the module doesn't need it.

```rust
#[cfg(test)]
use std::time::Duration;
```

## Flow control

At most 512 KiB of output is in flight: sent to the view and not yet
acknowledged.

```rust
pub const MAX_IN_FLIGHT: usize = 512 * 1024;
```

The reader and the caller share one piece of state under a mutex: the number
of bytes in flight, and whether the terminal has been closed. The condition
variable wakes a reader that is paused, either because acknowledgements have
brought the count down or because the terminal has closed.

```rust
type Flow = Arc<(Mutex<(usize, bool)>, Condvar)>;
```

## How a shell ended

A shell can end in four ways: it exits with a status (0 is a clean exit), a
signal ends it (kept as the signal's description), it couldn't start (and
why), or it ended but its status couldn't be read (and why). The browser
uses `CouldntStart` itself, in `main.rs`, when `spawn` fails, so that a
terminal whose shell never started ends the same way as one whose shell
ended.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Ended {
    Exited(u32),
    Signal(String),
    CouldntStart(String),
    Unknown(String),
}
```

When a shell ends, its terminal entry ends with it (D53), and `main.rs`
shows `notice` in the navigation bar. A clean exit gives no notice; any
other end gives a one-line sentence saying it was an error, and why. Signal
descriptions and error messages come from outside this code, so any control
character in the sentence, a line break for instance, is replaced with a
space to keep it to one line.

```rust
impl Ended {
    pub fn notice(&self) -> Option<String> {
        let text = match self {
            Ended::Exited(0) => return None,
            Ended::Exited(status) => format!("The shell ended with an error (exit status {status})."),
            Ended::Signal(signal) => format!("The shell ended with an error (signal: {signal})."),
            Ended::CouldntStart(why) => format!("The shell ended with an error: it couldn't start ({why})."),
            Ended::Unknown(why) => format!("The shell ended with an error (its status couldn't be read: {why})."),
        };
        Some(text.chars().map(|c| if c.is_control() { ' ' } else { c }).collect())
    }
}
```

portable-pty reports an end as an `ExitStatus`, which has a signal's
description when a signal ended the process, and an exit code otherwise.

```rust
impl From<ExitStatus> for Ended {
    fn from(status: ExitStatus) -> Ended {
        match status.signal() {
            Some(signal) => Ended::Signal(signal.to_string()),
            None => Ended::Exited(status.exit_code()),
        }
    }
}
```

## The exit callback

`spawn` accepts two kinds of exit callback: a closure that takes how the
shell ended (what `main.rs` passes), or one that takes nothing (what most
tests pass). `OnExit` is the trait both implement. Its type parameter `How`
exists only to tell the two implementations apart: without it they would be
two implementations of the same trait for any `F`, which Rust refuses as
overlapping. With it, the compiler infers `How` from the closure's
signature.

```rust
pub trait OnExit<How>: Send + 'static {
    fn ended(self, how: Ended);
}

impl<F: FnOnce(Ended) + Send + 'static> OnExit<Ended> for F {
    fn ended(self, how: Ended) {
        self(how)
    }
}

impl<F: FnOnce() + Send + 'static> OnExit<()> for F {
    fn ended(self, _how: Ended) {
        self()
    }
}
```

## The terminal

A `Pty` holds what closes the reader's and writer's handles (`_closing`), the
sending end of the writer's input queue, the shared flow state, and the
master side, which it keeps for resizing.

Rust drops a struct's fields in the order they are declared, after the
struct's own `drop` has run, and the order here is the order of closing.
`Drop::drop` (below) first wakes a paused reader. Then `_closing` is dropped,
which wakes the reader and writer threads so they end and close their
handles on the master. Then `input` is dropped, which ends the writer's
queue, so a writer that was idle ends too. `master` is dropped last, and
closes the master's own handle.

```rust
pub struct Pty {
    _closing: device::Closing,
    input: mpsc::Sender<Vec<u8>>,
    flow: Flow,
    master: Box<dyn MasterPty + Send>,
}
```

Two small helpers: portable-pty reports errors as `anyhow` errors, which
`to_io` turns into `std::io::Error`s carrying the same message, and `size`
builds a portable-pty size from columns and rows (the pixel size is unused,
so it is 0).

```rust
fn to_io(e: impl std::fmt::Display) -> std::io::Error {
    std::io::Error::other(e.to_string())
}

fn size(cols: u16, rows: u16) -> PtySize {
    PtySize { rows, cols, pixel_width: 0, pixel_height: 0 }
}
```

### Starting a shell

`spawn` starts a shell in a new terminal of `cols` by `rows`. `program` is
`None` for the user's default shell, which portable-pty starts as a login
shell, or a program and its arguments, which the tests use (and `main.rs`
too, when a test run names a shell in `UB_TEST_SHELL`).

`on_output` receives everything the shell writes while the terminal is open,
in chunks; each chunk counts as in flight until it is acknowledged with
`ack`. `on_exit` is called once, from another thread, when the shell has
ended, with how it ended. Output written just before the end may arrive after
it, since output and the end come from different threads.

```rust
impl Pty {
    pub fn spawn<How>(
        program: Option<&[&str]>,
        cols: u16,
        rows: u16,
        on_output: impl Fn(Vec<u8>) + Send + 'static,
        on_exit: impl OnExit<How>,
    ) -> std::io::Result<Pty> {
        let pair = native_pty_system().openpty(size(cols, rows)).map_err(to_io)?;
        let mut cmd = match program {
            None => CommandBuilder::new_default_prog(),
            Some(argv) => {
                let mut c = CommandBuilder::new(argv[0]);
                c.args(&argv[1..]);
                c
            }
        };
```

The shell is told it runs in an xterm-compatible terminal with 256 colours
and 24-bit colour, which is what the terminal view (xterm.js) draws, and it
starts in the user's home folder when there is one.

```rust
        cmd.env("TERM", "xterm-256color");
        cmd.env("COLORTERM", "truecolor");
        if let Some(home) = dirs::home_dir() {
            cmd.cwd(home);
        }
```

Everything that can fail is done before the shell starts, so a failed
`spawn` leaves no shell behind: the reader's and writer's handles are made
first (see "The master side" below), and only then is the shell started on
the terminal's other side. The browser's own handle on that side is closed
straight away. Only the shell and its programs then hold the terminal open,
so it hangs up once they have all closed it.

```rust
        let (mut reader, mut writer, closing) = device::open(&*pair.master)?;
        let mut child = pair.slave.spawn_command(cmd).map_err(to_io)?;
        drop(pair.slave);
```

The waiter thread owns the child and waits for it. It reports the end
whenever it comes, even after the `Pty` has been dropped, and the thread
lasts as long as the shell does.

```rust
        std::thread::spawn(move || {
            let how = match child.wait() {
                Ok(status) => status.into(),
                Err(e) => Ended::Unknown(e.to_string()),
            };
            on_exit.ended(how);
        });
```

The reader thread reads up to 16 KiB at a time, until end-of-file, an error,
or the terminal is closed; its handle closes when the thread ends. After each
read it checks whether the terminal has been closed, so that no output is
delivered once it has. After handing a chunk on, it adds the chunk to the
count in flight and, while the count is over the limit, waits for
acknowledgements or the close. A chunk is sent before it is counted, so the
count can exceed `MAX_IN_FLIGHT` by up to one read.

```rust
        let flow: Flow = Arc::new((Mutex::new((0, false)), Condvar::new()));
        let reader_flow = flow.clone();
        std::thread::spawn(move || {
            let mut buf = [0u8; 16 * 1024];
            while let Ok(n @ 1..) = reader.read(&mut buf) {
                let (lock, wake) = &*reader_flow;
                if lock.lock().expect("flow lock").1 {
                    break;
                }
                on_output(buf[..n].to_vec());
                let mut state = lock.lock().expect("flow lock");
                state.0 += n;
                while state.0 > MAX_IN_FLIGHT && !state.1 {
                    state = wake.wait(state).expect("flow lock");
                }
                if state.1 {
                    break;
                }
            }
        });
```

The writer thread writes each queued piece of input in full. It stops at the
first write that fails, and since every write fails at once after the
terminal closes, input still queued then is dropped. It also stops when the
queue's sending end, held by the `Pty`, is dropped.

```rust
        let (tx, rx) = mpsc::channel::<Vec<u8>>();
        std::thread::spawn(move || {
            for data in rx {
                if writer.write_all(&data).is_err() {
                    break;
                }
            }
        });

        Ok(Pty { _closing: closing, input: tx, flow, master: pair.master })
    }
```

### Input, size and acknowledgements

`write` queues input for the shell and never blocks. It fails only once the
writer thread has stopped, which happens after a write to the terminal has
failed.

```rust
    pub fn write(&self, data: &[u8]) -> std::io::Result<()> {
        self.input.send(data.to_vec()).map_err(|_| std::io::Error::other("the shell has ended"))
    }
```

`resize` sets the terminal's size. A failure is ignored.

```rust
    pub fn resize(&self, cols: u16, rows: u16) {
        let _ = self.master.resize(size(cols, rows));
    }
```

`ack` records that the view has drawn `bytes` of output and wakes the reader
if it is paused. The subtraction saturates, so acknowledging more than is in
flight brings the count to zero rather than wrapping it round.

```rust
    pub fn ack(&self, bytes: usize) {
        let (lock, wake) = &*self.flow;
        let mut state = lock.lock().expect("flow lock");
        state.0 = state.0.saturating_sub(bytes);
        wake.notify_all();
    }
}
```

### Closing

Nothing in the `Pty`'s `drop` waits or signals: the fields close the terminal
as they drop, in the order given with the struct. `drop` itself only marks
the terminal closed and wakes the reader, so that a reader paused for
acknowledgements stops waiting and ends. Unlike the reader, `drop` doesn't
panic if the lock is poisoned (a thread panicked while holding it): it skips
the mark and still wakes the reader.

```rust
impl Drop for Pty {
    fn drop(&mut self) {
        let (lock, wake) = &*self.flow;
        if let Ok(mut state) = lock.lock() {
            state.1 = true;
        }
        wake.notify_all();
    }
}
```

## The master side

This is the terminal's master side as the reader and writer threads use it.
There is only a Unix version.

Each thread has its own handle: a duplicate of the master's file descriptor.
portable-pty offers a writer of its own for the master, but that writer types
a newline and the end-of-input character into the terminal when it is
dropped, and closing must type nothing (D53). Using duplicated descriptors
means portable-pty's writer is never made.

Each handle waits on two things at once: its descriptor, and one end of a
socket pair whose other end `Closing` holds. Dropping `Closing` closes that
end, which wakes both threads, and they end and close their handles. The
waiting is done with `filedescriptor::poll`, portable-pty's own: `poll` on
Linux, and `select` on macOS, whose `poll` doesn't support devices such as a
terminal.

```rust
#[cfg(unix)]
mod device {
    use std::fs::File;
    use std::io::{Error, ErrorKind, Read, Result, Write};
    use std::os::fd::{AsRawFd, BorrowedFd, RawFd};
    use std::os::unix::net::UnixStream;
    use std::sync::Arc;

    use filedescriptor::{pollfd, Error as FdError, POLLERR, POLLHUP, POLLIN, POLLOUT};
    use portable_pty::MasterPty;
```

`Closing` holds the socket only so that dropping it closes it; nothing reads
the field, hence the `allow`.

```rust
    pub struct Closing(#[allow(dead_code)] UnixStream);
```

A `Handle` is one thread's own descriptor on the master, and a shared
reference to the socket end it watches for the close.

```rust
    pub struct Handle {
        file: File,
        closing: Arc<UnixStream>,
    }
```

Waiting ends in one of two ways: the master is ready, or the terminal has
been closed. When the master is ready it may also report that it has hung
up, which it does once no program has the terminal open any longer.

```rust
    enum Ready {
        Master { hung_up: bool },
        Closed,
    }
```

### Making the handles

`open` makes the two handles on `master`, one for reading and one for
writing, and the `Closing` that closes them.

The descriptor is borrowed, not owned: it belongs to `master`, which stays
open while it is borrowed here, and is only duplicated. Before duplicating,
the descriptor is made non-blocking, so that a thread waits only in `wait`,
where the close can wake it, never in a `read` or `write`. The flag belongs
to the open file the descriptors share, so it applies to the duplicates and
to `master`'s own descriptor alike.

```rust
    pub fn open(master: &dyn MasterPty) -> Result<(Handle, Handle, Closing)> {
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
        let handle = || -> Result<Handle> {
            Ok(Handle { file: File::from(master_fd.try_clone_to_owned()?), closing: closing.clone() })
        };
        Ok((handle()?, handle()?, Closing(closer)))
    }
```

### Waiting

`wait` blocks, with no timeout, until the master is ready for `events` or the
terminal is closed. The close is checked first, so a busy shell whose master
is always ready can't hold it off. A wait interrupted by a signal is retried.
An invalid descriptor is an error. If neither is ready, it waits again.

```rust
    impl Handle {
        fn wait(&self, events: libc::c_short) -> Result<Ready> {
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
                    return Ok(Ready::Closed);
                }
                let got = fds[0].revents;
                if got & libc::POLLNVAL != 0 {
                    return Err(Error::other("the terminal's descriptor is invalid"));
                }
                if got != 0 {
                    return Ok(Ready::Master { hung_up: got & (POLLHUP | POLLERR) != 0 });
                }
            }
        }
```

### Reading

`read` returns output, or `Ok(0)` at end-of-file or once the terminal is
closed, which is what ends the reader thread's loop. Two errors also mean
end-of-file here. The master's read fails with `EIO` once the terminal's
programs have all closed it. And a read that would block on a master that
has hung up means there is nothing left to read; on a master that hasn't, the
wait reported it ready with nothing to read yet, and the read waits again.

```rust
        pub fn read(&mut self, buf: &mut [u8]) -> Result<usize> {
            loop {
                let hung_up = match self.wait(POLLIN)? {
                    Ready::Closed => return Ok(0),
                    Ready::Master { hung_up } => hung_up,
                };
                match self.file.read(buf) {
                    Ok(n) => return Ok(n),
                    Err(e) if e.raw_os_error() == Some(libc::EIO) => return Ok(0),
                    Err(e) if e.kind() == ErrorKind::Interrupted => continue,
                    Err(e) if e.kind() == ErrorKind::WouldBlock => {
                        if hung_up {
                            return Ok(0);
                        }
                    }
                    Err(e) => return Err(e),
                }
            }
        }
```

### Writing

`write_all` writes all of `data`, waiting for room as often as it needs to,
and fails once the terminal is closed or has hung up. A write that is interrupted or would block is retried
after the next wait.

```rust
        pub fn write_all(&mut self, mut data: &[u8]) -> Result<()> {
            while !data.is_empty() {
                match self.wait(POLLOUT)? {
                    Ready::Closed => return Err(Error::other("the terminal is closed")),
                    Ready::Master { hung_up: true } => return Err(Error::other("the terminal is hung up")),
                    Ready::Master { hung_up: false } => {}
                }
                match self.file.write(data) {
                    Ok(0) => return Err(ErrorKind::WriteZero.into()),
                    Ok(n) => data = &data[n..],
                    Err(e) if matches!(e.kind(), ErrorKind::Interrupted | ErrorKind::WouldBlock) => {}
                    Err(e) => return Err(e),
                }
            }
            Ok(())
        }
    }
}
```
