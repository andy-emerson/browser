//! A shell in a pseudo-terminal (WHY.md D11), via portable-pty.
//!
//! Output is read on a background thread and handed to a callback; the
//! browser forwards it to the terminal view. The reader pauses once
//! `MAX_IN_FLIGHT` bytes are sent but not yet acknowledged as drawn, so a
//! program printing without end can't flood the browser, and keystrokes such
//! as Ctrl-C never wait behind a backlog.
//!
//! Input is written on its own thread, so a program that isn't reading its
//! input never blocks the browser.
//!
//! Dropping a `Pty` closes the terminal, as closing a desktop terminal's
//! window does (D53). The terminal's foreground process group gets the
//! hangup signal, and every handle the browser holds on the terminal's
//! master side is closed: the reader's and writer's threads are woken and
//! close theirs, and the master's own is closed with the `Pty`. The
//! operating system then hangs the terminal up: the shell, which leads the
//! terminal's session, gets the hangup signal and passes it on to its jobs,
//! and a program still running sees the terminal closed (reads end, writes
//! fail). Each program can tidy up before it ends. Nothing is killed, so a
//! program the user detached (disowned, or ignoring hangup) keeps running.
//! Closing never types into the terminal, and nothing outside the session
//! is signalled.
//!
//! A waiter thread reports when the shell ends, and how.

use std::sync::mpsc;
use std::sync::{Arc, Condvar, Mutex};

use portable_pty::{native_pty_system, CommandBuilder, ExitStatus, MasterPty, PtySize};

// The tests use it through `super::*`.
#[cfg(test)]
use std::time::Duration;

/// Most output bytes sent to the view and not yet acknowledged.
pub const MAX_IN_FLIGHT: usize = 512 * 1024;

/// Bytes in flight, and whether the terminal has been closed.
type Flow = Arc<(Mutex<(usize, bool)>, Condvar)>;

/// How a shell ended.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Ended {
    /// It exited with this status; 0 is a clean exit.
    Exited(u32),
    /// A signal ended it; the signal's description.
    Signal(String),
    /// It couldn't start, and why.
    CouldntStart(String),
    /// It ended, but its status couldn't be read, and why.
    Unknown(String),
}

impl Ended {
    /// A one-line notice for an end with an error; `None` for a clean exit.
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

impl From<ExitStatus> for Ended {
    fn from(status: ExitStatus) -> Ended {
        match status.signal() {
            Some(signal) => Ended::Signal(signal.to_string()),
            None => Ended::Exited(status.exit_code()),
        }
    }
}

/// What a shell's end is reported to: a closure that takes how it ended, or
/// one that takes nothing.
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

// Fields drop in order, after `drop`: `_closing` wakes the reader and writer
// threads, which then close their handles on the master; `master` closes
// the master's own.
pub struct Pty {
    _closing: device::Closing,
    input: mpsc::Sender<Vec<u8>>,
    flow: Flow,
    master: Box<dyn MasterPty + Send>,
}

fn to_io(e: impl std::fmt::Display) -> std::io::Error {
    std::io::Error::other(e.to_string())
}

fn size(cols: u16, rows: u16) -> PtySize {
    PtySize { rows, cols, pixel_width: 0, pixel_height: 0 }
}

impl Pty {
    /// Starts a shell. `program` is `None` for the user's default shell (as
    /// a login shell), or a program and arguments for tests.
    ///
    /// `on_output` receives everything the shell writes while the terminal
    /// is open; each chunk counts as in flight until `ack`ed. `on_exit` is
    /// called once, from another thread, when the shell has ended, with how
    /// it ended. Output written just before the end may arrive after it.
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
        cmd.env("TERM", "xterm-256color");
        cmd.env("COLORTERM", "truecolor");
        if let Some(home) = dirs::home_dir() {
            cmd.cwd(home);
        }
        // Everything that can fail is done before the shell starts, so a
        // failed spawn leaves no shell behind.
        let (mut reader, mut writer, closing) = device::open(&*pair.master)?;
        let mut child = pair.slave.spawn_command(cmd).map_err(to_io)?;
        drop(pair.slave);

        std::thread::spawn(move || {
            let how = match child.wait() {
                Ok(status) => status.into(),
                Err(e) => Ended::Unknown(e.to_string()),
            };
            on_exit.ended(how);
        });

        let flow: Flow = Arc::new((Mutex::new((0, false)), Condvar::new()));
        let reader_flow = flow.clone();
        std::thread::spawn(move || {
            let mut buf = [0u8; 16 * 1024];
            // Until end-of-file, an error, or the terminal is closed; the
            // reader's handle closes when the thread ends.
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

        let (tx, rx) = mpsc::channel::<Vec<u8>>();
        std::thread::spawn(move || {
            // Input still queued when the terminal closes is dropped: once
            // closed, every write fails at once.
            for data in rx {
                if writer.write_all(&data).is_err() {
                    break;
                }
            }
        });

        Ok(Pty { _closing: closing, input: tx, flow, master: pair.master })
    }

    /// Queues input for the shell. It never blocks.
    pub fn write(&self, data: &[u8]) -> std::io::Result<()> {
        self.input.send(data.to_vec()).map_err(|_| std::io::Error::other("the shell has ended"))
    }

    pub fn resize(&self, cols: u16, rows: u16) {
        let _ = self.master.resize(size(cols, rows));
    }

    /// The view has drawn `bytes` of output.
    pub fn ack(&self, bytes: usize) {
        let (lock, wake) = &*self.flow;
        let mut state = lock.lock().expect("flow lock");
        state.0 = state.0.saturating_sub(bytes);
        wake.notify_all();
    }
}

impl Drop for Pty {
    // Nothing here waits. The fields close the terminal as they drop.
    fn drop(&mut self) {
        // A reader paused for acknowledgement stops waiting and ends.
        {
            let (lock, wake) = &*self.flow;
            if let Ok(mut state) = lock.lock() {
                state.1 = true;
            }
            wake.notify_all();
        }
        device::hang_up_foreground(&*self.master);
    }
}

/// The terminal's master side as the reader and writer threads use it, on
/// Unix: each thread has its own handle (a duplicate of the master's file
/// descriptor, so portable-pty's writer, which types a newline and the
/// end-of-input character when dropped, is never made), and waits with
/// `poll` on it and on a socket whose other end `Closing` holds. Dropping
/// `Closing` wakes both threads, which end and close their handles.
#[cfg(unix)]
mod device {
    use std::fs::File;
    use std::io::{Error, ErrorKind, Read, Result, Write};
    use std::os::fd::{AsRawFd, BorrowedFd, RawFd};
    use std::os::unix::net::UnixStream;
    use std::sync::Arc;

    use portable_pty::MasterPty;

    /// Dropping it closes the terminal to both threads' handles.
    pub struct Closing(#[allow(dead_code)] UnixStream);

    /// One thread's handle on the master.
    pub struct Handle {
        file: File,
        closing: Arc<UnixStream>,
    }

    enum Ready {
        /// The master is ready; `hung_up` once no program has the terminal open.
        Master { hung_up: bool },
        /// The terminal has been closed.
        Closed,
    }

    /// Two handles on `master`, for reading and writing, and what closes them.
    pub fn open(master: &dyn MasterPty) -> Result<(Handle, Handle, Closing)> {
        let fd = master.as_raw_fd().ok_or_else(|| Error::other("the terminal has no file descriptor"))?;
        // SAFETY: `fd` is the master's, which stays open while `master` is borrowed.
        let master_fd = unsafe { BorrowedFd::borrow_raw(fd) };
        // Non-blocking, so a thread waits only in `poll`, where closing wakes it.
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

    impl Handle {
        fn wait(&self, events: libc::c_short) -> Result<Ready> {
            loop {
                let pollfd = |fd: RawFd, events| libc::pollfd { fd, events, revents: 0 };
                let mut fds = [pollfd(self.file.as_raw_fd(), events), pollfd(self.closing.as_raw_fd(), libc::POLLIN)];
                // SAFETY: poll writes only into `fds`, whose length it is given.
                if unsafe { libc::poll(fds.as_mut_ptr(), fds.len() as libc::nfds_t, -1) } < 0 {
                    let e = Error::last_os_error();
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
                    return Ok(Ready::Master { hung_up: got & (libc::POLLHUP | libc::POLLERR) != 0 });
                }
            }
        }

        /// Reads output; `Ok(0)` at end-of-file, or once the terminal is closed.
        pub fn read(&mut self, buf: &mut [u8]) -> Result<usize> {
            loop {
                let hung_up = match self.wait(libc::POLLIN)? {
                    Ready::Closed => return Ok(0),
                    Ready::Master { hung_up } => hung_up,
                };
                match self.file.read(buf) {
                    Ok(n) => return Ok(n),
                    // The terminal's programs have all closed it.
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

        /// Writes all of `data`, or fails once the terminal is closed.
        pub fn write_all(&mut self, mut data: &[u8]) -> Result<()> {
            while !data.is_empty() {
                match self.wait(libc::POLLOUT)? {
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

    /// Sends the hangup signal to the terminal's foreground process group.
    ///
    /// The operating system hangs up only the session's leader (the shell)
    /// when the master is closed; the foreground group is otherwise left to
    /// the shell, which doesn't pass it on if it ignores hangup itself. Linux
    /// can't be asked to signal the group itself with hangup (`TIOCSIG`
    /// takes only interrupt, quit and suspend), so the group is read and
    /// signalled here. The terminal's foreground group is always in its
    /// session; the browser's own group is never signalled.
    pub fn hang_up_foreground(master: &dyn MasterPty) {
        let Some(group) = master.process_group_leader() else { return };
        // SAFETY: getpgrp and kill have no memory-safety requirements.
        unsafe {
            if group > 1 && group != libc::getpgrp() {
                libc::kill(-group, libc::SIGHUP);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    fn collect(rx: &mpsc::Receiver<Vec<u8>>, until: &str) -> String {
        let mut out = String::new();
        let deadline = Instant::now() + Duration::from_secs(10);
        while Instant::now() < deadline && !out.contains(until) {
            if let Ok(chunk) = rx.recv_timeout(Duration::from_millis(100)) {
                out.push_str(&String::from_utf8_lossy(&chunk));
            }
        }
        out
    }

    /// Spawns and acknowledges all output at once, as a view would.
    fn spawn(argv: &[&str]) -> (Arc<Pty>, mpsc::Receiver<Vec<u8>>) {
        let (tx, rx) = mpsc::channel();
        let pty = Pty::spawn(Some(argv), 80, 24, move |b| { let _ = tx.send(b); }, || {}).unwrap();
        (Arc::new(pty), rx)
    }

    #[test]
    fn input_reaches_the_shell_and_output_comes_back() {
        let (pty, rx) = spawn(&["/bin/sh"]);
        pty.write(b"echo round-$((20+3))-trip\n").unwrap();
        assert!(collect(&rx, "round-23-trip").contains("round-23-trip"));
    }

    #[test]
    fn resizing_reaches_the_shell() {
        let (pty, rx) = spawn(&["/bin/sh"]);
        pty.resize(101, 37);
        pty.write(b"stty size\n").unwrap();
        assert!(collect(&rx, "37 101").contains("37 101"));
    }

    #[test]
    fn shell_exit_is_reported_after_its_output() {
        let (tx, rx) = mpsc::channel();
        let (exit_tx, exit_rx) = mpsc::channel();
        let _pty = Pty::spawn(
            Some(&["/bin/sh", "-c", "echo bye; exit 3"]),
            80,
            24,
            move |b| { let _ = tx.send(b); },
            move || { let _ = exit_tx.send(()); },
        )
        .unwrap();
        assert!(collect(&rx, "bye").contains("bye"));
        assert!(exit_rx.recv_timeout(Duration::from_secs(10)).is_ok());
    }

    #[test]
    fn dropping_ends_the_shell() {
        let (exit_tx, exit_rx) = mpsc::channel();
        let pty = Pty::spawn(Some(&["/bin/sh"]), 80, 24, |_| {}, move || { let _ = exit_tx.send(()); }).unwrap();
        drop(pty);
        assert!(exit_rx.recv_timeout(Duration::from_secs(10)).is_ok());
    }

    // Closing a terminal behaves exactly like closing a desktop terminal's
    // window (D53), and the browser sends no signal of its own: it closes
    // its handles on the master, and the operating system hangs up the
    // shell, which leads the terminal's session. A shell that doesn't ignore
    // hangup passes it on to its jobs (bash signals each job's group), so
    // its foreground program, background jobs and pipelines end. A shell
    // that ignores hangup keeps running, and so does its foreground program,
    // which no hangup reaches; it sees the terminal closed. A program that
    // ignores hangup, or that no hangup reaches, keeps running. Nothing
    // outside the session is signalled.

    /// True once `pid` has ended (gone, or a zombie nobody has reaped yet).
    fn ended(pid: i32) -> bool {
        match std::fs::read_to_string(format!("/proc/{pid}/stat")) {
            Err(_) => true,
            Ok(stat) => stat.rsplit(')').next().map_or(false, |rest| rest.trim_start().starts_with('Z')),
        }
    }

    /// The fields of /proc/<pid>/stat after the command name: state, ppid,
    /// pgrp, session, tpgid (the terminal's foreground group).
    fn stat(pid: i32) -> Option<(char, i32, i32, i32, i32)> {
        let s = std::fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
        let f: Vec<&str> = s.rsplit_once(')')?.1.split_whitespace().collect();
        let n = |i: usize| f.get(i).and_then(|v| v.parse().ok());
        Some((f.first()?.chars().next()?, n(1)?, n(2)?, n(3)?, n(5)?))
    }

    fn pgrp(pid: i32) -> i32 {
        stat(pid).expect("running").2
    }

    fn session(pid: i32) -> i32 {
        stat(pid).expect("running").3
    }

    fn foreground_group(pid: i32) -> i32 {
        stat(pid).expect("running").4
    }

    fn ignores_hangup(pid: i32) -> bool {
        let status = std::fs::read_to_string(format!("/proc/{pid}/status")).expect("running");
        let mask = status.lines().find_map(|l| l.strip_prefix("SigIgn:")).expect("SigIgn");
        u64::from_str_radix(mask.trim(), 16).unwrap() & 1 << (libc::SIGHUP - 1) != 0
    }

    /// Live (not zombie) processes in session `sid`.
    fn in_session(sid: i32) -> Vec<i32> {
        let mut pids = Vec::new();
        for entry in std::fs::read_dir("/proc").unwrap().flatten() {
            if let Some(pid) = entry.file_name().to_str().and_then(|n| n.parse::<i32>().ok()) {
                if matches!(stat(pid), Some((state, _, _, s, _)) if s == sid && state != 'Z') {
                    pids.push(pid);
                }
            }
        }
        pids
    }

    /// The number after the last `tag=` in `out`.
    fn marker(out: &str, tag: &str) -> i32 {
        let key = format!("{tag}=");
        let at = out.rfind(&key).unwrap_or_else(|| panic!("no {key} in {out:?}"));
        out[at + key.len()..].chars().take_while(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap()
    }

    /// An interactive bash, so job control behaves as in a user's shell,
    /// and its PID. Markers are built by printf, so an echoed command line
    /// can't match them.
    fn interactive_shell() -> (Arc<Pty>, mpsc::Receiver<Vec<u8>>, i32) {
        let (pty, rx) = spawn(&["/bin/bash", "--norc", "--noprofile", "-i"]);
        pty.write(b"unset HISTFILE; printf 'SH%s=%s;RDY%s\\n' -PID $$ X\n").unwrap();
        let shell = marker(&collect(&rx, "RDYX"), "SH-PID");
        assert_eq!(session(shell), shell, "the shell leads the terminal's session");
        (pty, rx, shell)
    }

    /// How long a program that keeps running must still be running after
    /// the terminal is closed.
    const KEEPS_RUNNING_FOR: Duration = Duration::from_millis(1500);

    /// What closing the terminal did, observed from outside it.
    struct Closed {
        /// How long dropping the `Pty` took.
        took: Duration,
        /// Of the processes expected to end, those still running 3 s after.
        not_ended: Vec<i32>,
        /// Of the processes expected to keep running, those that had ended
        /// `KEEPS_RUNNING_FOR` after.
        ended_early: Vec<i32>,
        /// Anything else still running in the terminal's session.
        others: Vec<i32>,
    }

    /// Closes the terminal, then waits until each of `must_end` has ended
    /// (at most 3 s) and at least `KEEPS_RUNNING_FOR` has passed, and
    /// reports. Everything left in the session, and each of `keeps`, is
    /// killed before returning, so no test leaves processes behind.
    fn close(pty: Arc<Pty>, shell: i32, must_end: &[i32], keeps: &[i32]) -> Closed {
        let pty = Arc::try_unwrap(pty).ok().expect("the only reference");
        let start = Instant::now();
        drop(pty);
        let took = start.elapsed();
        let deadline = start + Duration::from_secs(3);
        while must_end.iter().any(|&p| !ended(p)) && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(50));
        }
        if let Some(rest) = (start + KEEPS_RUNNING_FOR).checked_duration_since(Instant::now()) {
            std::thread::sleep(rest);
        }
        let not_ended: Vec<i32> = must_end.iter().copied().filter(|&p| !ended(p)).collect();
        let ended_early: Vec<i32> = keeps.iter().copied().filter(|&p| ended(p)).collect();
        let others: Vec<i32> =
            in_session(shell).into_iter().filter(|p| !keeps.contains(p) && !must_end.contains(p)).collect();
        for &p in keeps.iter().chain(&not_ended).chain(&others) {
            if !ended(p) {
                unsafe { libc::kill(p, libc::SIGKILL) };
            }
        }
        for p in in_session(shell) {
            unsafe { libc::kill(p, libc::SIGKILL) };
        }
        Closed { took, not_ended, ended_early, others }
    }

    impl Closed {
        /// Asserts the outcome: the drop didn't wait, everything expected
        /// to end did, everything expected to keep running did, and nothing
        /// else was left running in the session.
        fn assert(&self, what: &str) {
            assert!(self.took < Duration::from_millis(50), "dropping waited {:?}", self.took);
            assert!(self.not_ended.is_empty(), "{what}: still running 3 s after the close: {:?}", self.not_ended);
            assert!(
                self.ended_early.is_empty(),
                "{what}: ended within {KEEPS_RUNNING_FOR:?} of the close, but should keep running: {:?}",
                self.ended_early
            );
            assert!(self.others.is_empty(), "{what}: something else still runs in the session: {:?}", self.others);
        }
    }

    #[test]
    fn dropping_ends_an_interactive_shell() {
        let (pty, _rx, shell) = interactive_shell();
        // Control: the shell is running.
        assert!(!ended(shell));
        close(pty, shell, &[shell], &[]).assert("the interactive shell");
    }

    #[test]
    fn dropping_ends_a_foreground_program() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'printf \"FG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30'\n").unwrap();
        let fg = marker(&collect(&rx, "ENDX"), "FG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: a running foreground job of this terminal's shell that
        // doesn't ignore hangup.
        assert!(!ended(fg));
        assert_eq!(session(fg), shell);
        assert_ne!(pgrp(fg), pgrp(shell), "a job of its own");
        assert_eq!(pgrp(fg), foreground_group(fg), "in the foreground");
        assert!(!ignores_hangup(fg));
        close(pty, shell, &[shell, fg], &[]).assert(&format!("foreground program {fg}"));
    }

    #[test]
    fn dropping_leaves_a_foreground_program_that_ignores_hangup_running() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'trap \"\" HUP; printf \"FG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30'\n").unwrap();
        let fg = marker(&collect(&rx, "ENDX"), "FG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: a running foreground job that ignores hangup.
        assert!(!ended(fg));
        assert_eq!(session(fg), shell);
        assert_ne!(pgrp(fg), pgrp(shell), "a job of its own");
        assert_eq!(pgrp(fg), foreground_group(fg), "in the foreground");
        assert!(ignores_hangup(fg));
        // Control that the hangup was sent: the shell ends.
        close(pty, shell, &[shell], &[fg]).assert(&format!("hangup-ignoring foreground program {fg}"));
    }

    #[test]
    fn dropping_leaves_a_shell_that_ignores_hangup_and_its_foreground_group_running_on_a_closed_terminal() {
        // No job control: a non-interactive sh that ignores hangup leads the
        // session and its process group is the foreground one. A child in
        // that group resets hangup to the default and writes a byte to the
        // terminal every 0.1 s, recording the first write that fails.
        let rec = temp("leader-group-writes");
        let cmd = format!(
            "trap '' HUP; printf 'SH%s=%s;RDY%s\\n' -PID $$ X; \
             perl -e '$SIG{{HUP}} = q(DEFAULT); $| = 1; printf(qq(FG%s=%d;END%s\\n), q(-PID), $$, q(X)); \
             while (defined syswrite(STDOUT, q(.))) {{ select(undef, undef, undef, 0.1) }} \
             open(R, q(>>), $ARGV[0]); print R qq(write=err:), $!+0, qq(\\n); close R; sleep 30' {r} & \
             exec sleep 30",
            r = rec.display()
        );
        let (pty, rx) = spawn(&["/bin/sh", "-c", &cmd]);
        let out = collect(&rx, "ENDX");
        let leader = marker(&out, "SH-PID");
        let child = marker(&out, "FG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: the leader ignores hangup; the child, in the foreground
        // group of the same session, doesn't, and its writes still succeed.
        assert!(!ended(leader) && !ended(child));
        assert_eq!(session(leader), leader, "leads the terminal's session");
        assert_eq!(session(child), leader);
        assert_eq!(pgrp(child), foreground_group(child), "in the foreground");
        assert_eq!(pgrp(child), pgrp(leader), "in the leader's group");
        assert!(ignores_hangup(leader));
        assert!(!ignores_hangup(child));
        assert!(!rec.exists(), "control: the child's writes succeed while the terminal is open");
        let closed = close(pty, leader, &[], &[leader, child]);
        let got = std::fs::read_to_string(&rec).unwrap_or_default();
        let _ = std::fs::remove_file(&rec);
        closed.assert(&format!("hangup-ignoring session leader {leader} and its foreground child {child}"));
        // Control that the terminal was closed: the child's write fails.
        assert!(got.starts_with("write=err:"), "the foreground child {child} should see the terminal closed (a write fails): {got:?}");
    }

    #[test]
    fn dropping_ends_a_background_job() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n").unwrap();
        let job = marker(&collect(&rx, "ENDX"), "BG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: a running background job of this terminal's shell.
        assert!(!ended(job));
        assert_eq!(session(job), session(shell));
        assert_ne!(pgrp(job), pgrp(shell), "a job of its own");
        assert_ne!(pgrp(job), foreground_group(job), "in the background");
        assert!(!ignores_hangup(job));
        close(pty, shell, &[shell, job], &[]).assert(&format!("background job {job}"));
    }

    #[test]
    fn dropping_leaves_a_background_job_that_ignores_hangup_running() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'trap \"\" HUP; printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n").unwrap();
        let job = marker(&collect(&rx, "ENDX"), "BG-PID");
        // A sibling job that doesn't ignore hangup.
        pty.write(b"sh -c 'printf \"SB%s=%s;END%s\\n\" -PID $$ Y; exec sleep 30' &\n").unwrap();
        let sibling = marker(&collect(&rx, "ENDY"), "SB-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: two running background jobs, one ignoring hangup.
        for p in [job, sibling] {
            assert!(!ended(p));
            assert_eq!(session(p), session(shell));
            assert_ne!(pgrp(p), pgrp(shell), "a job of its own");
            assert_ne!(pgrp(p), foreground_group(p), "in the background");
        }
        assert!(ignores_hangup(job));
        assert!(!ignores_hangup(sibling));
        // Control that the hangup was sent and passed on: the shell and the
        // sibling job end.
        close(pty, shell, &[shell, sibling], &[job]).assert(&format!("hangup-ignoring background job {job}"));
    }

    #[test]
    fn dropping_leaves_a_disowned_job_running() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n").unwrap();
        let job = marker(&collect(&rx, "ENDX"), "BG-PID");
        pty.write(b"jobs; printf 'END%s\\n' Y\n").unwrap();
        let before = collect(&rx, "ENDY");
        pty.write(b"disown -a; jobs; printf 'END%s\\n' Z\n").unwrap();
        let after = collect(&rx, "ENDZ");
        // A sibling job, started after the disown, so still the shell's.
        pty.write(b"sh -c 'printf \"SB%s=%s;END%s\\n\" -PID $$ W; exec sleep 30' &\n").unwrap();
        let sibling = marker(&collect(&rx, "ENDW"), "SB-PID");
        pty.write(b"jobs; printf 'END%s\\n' V\n").unwrap();
        let listed = collect(&rx, "ENDV");
        std::thread::sleep(Duration::from_millis(300));
        // Control: it was a job, the shell no longer lists it, and it runs on
        // in this terminal's session; the sibling is listed.
        assert!(before.contains("Running"), "{before:?}");
        assert!(!after.contains("Running"), "{after:?}");
        assert!(listed.contains("Running"), "{listed:?}");
        for p in [job, sibling] {
            assert!(!ended(p));
            assert_eq!(session(p), session(shell));
            assert!(!ignores_hangup(p));
        }
        // Control that the hangup was sent and passed on: the shell and the
        // sibling job end.
        close(pty, shell, &[shell, sibling], &[job]).assert(&format!("disowned job {job}"));
    }

    #[test]
    fn dropping_leaves_a_program_that_started_its_own_process_group_running() {
        let (pty, rx, shell) = interactive_shell();
        // A foreground program whose child moves to a new process group
        // (setpgid, not setsid) and waits. Neither the shell's jobs nor the
        // foreground group include it, so no hangup reaches it.
        pty.write(
            b"perl -e 'if (!fork) { setpgrp(0, 0); printf(\"OG%s=%d;PP%s=%d;END%s\\n\", \"-PID\", $$, \"-PID\", getppid(), \"X\"); sleep 30; exit } wait'\n",
        )
        .unwrap();
        let out = collect(&rx, "ENDX");
        let own = marker(&out, "OG-PID");
        let parent = marker(&out, "PP-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: running in this terminal's session, leading a group that
        // is neither the shell's nor the foreground one; its parent is the
        // foreground program.
        assert!(!ended(own) && !ended(parent));
        assert_eq!(session(own), session(shell));
        assert_eq!(pgrp(own), own);
        assert_ne!(pgrp(own), pgrp(shell));
        assert_ne!(pgrp(own), foreground_group(own));
        assert_eq!(stat(own).unwrap().1, parent);
        assert_eq!(pgrp(parent), foreground_group(parent), "the parent is in the foreground");
        assert!(!ignores_hangup(own) && !ignores_hangup(parent));
        // Control that the hangup was sent: the shell and the foreground
        // parent end.
        close(pty, shell, &[shell, parent], &[own]).assert(&format!("own-group program {own}"));
    }

    #[test]
    fn dropping_signals_nothing_outside_the_session() {
        let (pty, rx, shell) = interactive_shell();
        // A program that leaves the session (setsid) and records any hangup
        // or termination signal it gets.
        let record = std::env::temp_dir().join(format!("pty-test-signals-{}-{}", std::process::id(), shell));
        let _ = std::fs::remove_file(&record);
        let cmd = format!(
            "setsid sh -c 'trap \"echo HUP >> {r}\" HUP; trap \"echo TERM >> {r}\" TERM; \
             printf \"OS%s=%s;END%s\\n\" -PID $$ X; while :; do sleep 0.1; done' &\n",
            r = record.display()
        );
        pty.write(cmd.as_bytes()).unwrap();
        let outside = marker(&collect(&rx, "ENDX"), "OS-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: running, in a session of its own, not ignoring hangup.
        assert!(!ended(outside));
        assert_eq!(session(outside), outside);
        assert_ne!(session(outside), shell);
        assert!(!ignores_hangup(outside));
        // Control that the hangup was sent: the shell ends.
        let closed = close(pty, shell, &[shell], &[]);
        let alive = !ended(outside);
        let got = std::fs::read_to_string(&record).unwrap_or_default();
        for p in in_session(outside) {
            unsafe { libc::kill(p, libc::SIGKILL) };
        }
        let _ = std::fs::remove_file(&record);
        closed.assert("the shell");
        assert!(alive, "the program outside the session {outside} ended");
        assert!(got.is_empty(), "the program outside the session was signalled: {got:?}");
    }

    /// Records each hangup it gets, with its PID, session and group, to the
    /// file named by its argument, after writing "ready" there.
    const HANGUP_RECORDER: &str = r#"
import os, signal, sys, time
rec = sys.argv[1]
def note(line):
    with open(rec, "a") as f:
        f.write(line + "\n")
signal.signal(signal.SIGHUP, lambda s, f: note("HUP pid=%d sid=%d pgrp=%d" % (os.getpid(), os.getsid(0), os.getpgrp())))
note("ready")
while True:
    time.sleep(0.1)
"#;

    /// True if `pid` has a handler installed for hangup.
    fn catches_hangup(pid: i32) -> bool {
        let status = std::fs::read_to_string(format!("/proc/{pid}/status")).expect("running");
        let mask = status.lines().find_map(|l| l.strip_prefix("SigCgt:")).expect("SigCgt");
        u64::from_str_radix(mask.trim(), 16).unwrap() & 1 << (libc::SIGHUP - 1) != 0
    }

    /// Starts `HANGUP_RECORDER` in a session of its own (setsid), with the
    /// PID `want`, by setting the kernel's last-allocated PID just below it
    /// and retrying while something else takes it first. Root only. Returns
    /// the child, or why it couldn't be arranged, and the attempts made.
    fn start_unrelated_with_pid(
        want: i32,
        script: &std::path::Path,
        rec: &std::path::Path,
    ) -> (Result<std::process::Child, String>, usize) {
        use std::os::unix::process::CommandExt;
        const ATTEMPTS: usize = 50;
        for attempt in 1..=ATTEMPTS {
            if let Err(e) = std::fs::write("/proc/sys/kernel/ns_last_pid", format!("{}", want - 1)) {
                return (Err(format!("can't write /proc/sys/kernel/ns_last_pid: {e}")), attempt);
            }
            let mut cmd = std::process::Command::new("/usr/bin/env");
            cmd.args(["python3", script.to_str().unwrap(), rec.to_str().unwrap()])
                .stdin(std::process::Stdio::null())
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null());
            // SAFETY: setsid is async-signal-safe.
            unsafe {
                cmd.pre_exec(|| if libc::setsid() == -1 { Err(std::io::Error::last_os_error()) } else { Ok(()) });
            }
            let mut child = match cmd.spawn() {
                Ok(c) => c,
                Err(e) => return (Err(format!("can't start python3: {e}")), attempt),
            };
            if child.id() as i32 == want {
                return (Ok(child), attempt);
            }
            let _ = child.kill();
            let _ = child.wait();
        }
        (Err(format!("PID {want} was taken by something else in each of {ATTEMPTS} attempts")), ATTEMPTS)
    }

    #[test]
    fn dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id() {
        // The reviewer's finding: once every member of the terminal's
        // foreground group has gone, the terminal still reports that group's
        // ID, and an unrelated process may later hold it as its PID, session
        // and group. Closing the terminal must not signal it.
        if unsafe { libc::geteuid() } != 0 {
            eprintln!("\n*** SKIPPED dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id: not root, so the PID can't be chosen (needs /proc/sys/kernel/ns_last_pid). NOTHING WAS CHECKED. ***\n");
            return;
        }
        let (pty, rx, shell) = interactive_shell();
        // A shell that ignores hangup passes none on to its jobs, so only the
        // `Pty` itself can signal the group.
        pty.write(b"trap '' HUP; printf 'TR%s\\n' -SET\n").unwrap();
        let _ = collect(&rx, "TR-SET");
        // A pipeline: `true` leads the job's group and exits; perl leaves the
        // group for one of its own and keeps the job running, so the shell
        // doesn't take the foreground back and the group is left empty.
        pty.write(
            b"true | perl -e '$g = getpgrp(); setpgrp(0, 0); printf(qq(DG%s=%d;MV=%d;OWN=%d;END%s\\n), q(-ID), $g, $$, getpgrp(), q(X)); sleep 30'\n",
        )
        .unwrap();
        let out = collect(&rx, "ENDX");
        let group = marker(&out, "DG-ID");
        let moved = marker(&out, "MV");
        // Wait for the shell to reap `true`, so the ID is free.
        let deadline = Instant::now() + Duration::from_secs(5);
        while std::path::Path::new(&format!("/proc/{group}")).exists() && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(20));
        }
        std::thread::sleep(Duration::from_millis(200));

        // Controls: the terminal's foreground group is `group`, as the `Pty`
        // reads it, and it has no members (no process has the ID, and the
        // group can't be signalled).
        let reported = pty.master.process_group_leader();
        assert_eq!(reported, Some(group), "control: tcgetpgrp on the master reports the job's group");
        assert_eq!(foreground_group(shell), group, "control: the shell's tpgid is the job's group");
        assert_ne!(group, pgrp(shell), "control: the job's group isn't the shell's");
        assert!(ignores_hangup(shell), "control: the shell ignores hangup");
        assert!(!std::path::Path::new(&format!("/proc/{group}")).exists(), "control: no process has PID {group}");
        let probe = unsafe { libc::kill(-group, 0) };
        assert_eq!(
            (probe, std::io::Error::last_os_error().raw_os_error()),
            (-1, Some(libc::ESRCH)),
            "control: group {group} has no members"
        );
        assert_eq!(pgrp(moved), moved, "control: perl left the group for its own");
        assert_eq!(session(moved), shell, "control: perl stays in the terminal's session");

        // An unrelated program takes the ID as its PID, session and group.
        let script = temp("hangup-recorder.py");
        std::fs::write(&script, HANGUP_RECORDER).unwrap();
        let rec = temp("hangup-record");
        let (started, attempts) = start_unrelated_with_pid(group, &script, &rec);
        let mut unrelated = match started {
            Ok(child) => {
                eprintln!("dead-group reuse: PID {group} obtained on attempt {attempts}");
                child
            }
            Err(why) => {
                close(pty, shell, &[], &[]);
                let _ = std::fs::remove_file(&script);
                eprintln!("\n*** SKIPPED dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id: {why} (after {attempts} attempt(s)). NOTHING WAS CHECKED. ***\n");
                return;
            }
        };
        let ready = wait_for_text(&rec, &["ready"], 5);
        // Controls: it holds the ID as PID, session and group, is outside the
        // terminal's session and the browser's group, catches hangup rather
        // than ignoring it, and the terminal still reports the same group.
        let pid = unrelated.id() as i32;
        let ok_ready = ready.lines().any(|l| l == "ready");
        let s = stat(pid);
        let catches = catches_hangup(pid);
        let ignores = ignores_hangup(pid);
        let still = pty.master.process_group_leader();
        // On a failed control, the unrelated program is killed before the
        // panic; the terminal's session is cleaned up as the `Pty` drops.
        let check = |cond: bool, what: &str| {
            if !cond {
                unsafe { libc::kill(pid, libc::SIGKILL) };
                panic!("control failed: {what} (stat {s:?}, record {ready:?})");
            }
        };
        check(ok_ready, "the unrelated program started and installed its handler");
        check(pid == group, "its PID is the dead group's ID");
        check(matches!(s, Some((_, _, g, sid, _)) if g == group && sid == group), "its session and group are that ID");
        check(group != shell, "it is outside the terminal's session");
        check(group != unsafe { libc::getpgrp() }, "it isn't in the browser's group");
        check(catches && !ignores, "it catches hangup and doesn't ignore it");
        check(still == Some(group), "the terminal still reports the dead group as foreground");

        // Close the terminal; `close` waits `KEEPS_RUNNING_FOR` (1.5 s).
        let closed = close(pty, shell, &[], &[]);
        let got = std::fs::read_to_string(&rec).unwrap_or_default();
        let hangups: Vec<&str> = got.lines().filter(|l| l.starts_with("HUP")).collect();

        // Control: it records a hangup sent to it directly.
        let before = got.lines().count();
        unsafe { libc::kill(pid, libc::SIGHUP) };
        let deadline = Instant::now() + Duration::from_secs(3);
        let mut records = false;
        while Instant::now() < deadline {
            let now = std::fs::read_to_string(&rec).unwrap_or_default();
            if now.lines().skip(before).any(|l| l.starts_with("HUP")) {
                records = true;
                break;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = unrelated.kill();
        let _ = unrelated.wait();
        let _ = std::fs::remove_file(&script);
        let _ = std::fs::remove_file(&rec);

        assert!(closed.took < Duration::from_millis(50), "dropping waited {:?}", closed.took);
        assert!(records, "control: the unrelated program records a hangup sent to it");
        assert!(
            hangups.is_empty(),
            "closing the terminal signalled an unrelated process {pid} (outside the session {shell}) that reused the dead foreground group's ID: {hangups:?}"
        );
    }

    // Closing never types into the terminal (D53): no newline, no
    // end-of-input character, nothing. A program reading from it sees the
    // terminal closed (end-of-file or an error), or keeps waiting; it never
    // receives a line or a byte.

    /// A unique path in the temporary folder for this test run.
    fn temp(tag: &str) -> std::path::PathBuf {
        static N: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
        let n = N.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let p = std::env::temp_dir().join(format!("pty-test-{tag}-{}-{n}", std::process::id()));
        let _ = std::fs::remove_file(&p);
        p
    }

    /// Waits up to `secs` for `path` to contain `what`; returns its text.
    fn wait_for_text(path: &std::path::Path, what: &[&str], secs: u64) -> String {
        let deadline = Instant::now() + Duration::from_secs(secs);
        loop {
            let text = std::fs::read_to_string(path).unwrap_or_default();
            if what.iter().any(|w| text.contains(w)) || Instant::now() >= deadline {
                return text;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }

    #[test]
    fn dropping_types_no_line_into_a_reading_program() {
        // The reviewer's reproduction: a foreground sh that ignores hangup
        // and is blocked in `read`. The first read is a control that a typed
        // line does reach it and is recorded.
        let first = temp("read-first");
        let second = temp("read-second");
        let cmd = format!(
            "trap '' HUP; printf 'RD%s=%s;END%s\\n' -PID $$ X; read a; echo \"got[$a] rc=$?\" > {f}; \
             printf 'RD%s\\n' -AGAIN; read x; echo \"got[$x] rc=$?\" > {s}; sleep 30",
            f = first.display(),
            s = second.display()
        );
        let (pty, rx) = spawn(&["/bin/sh", "-c", &cmd]);
        let pid = marker(&collect(&rx, "ENDX"), "RD-PID");
        pty.write(b"first\n").unwrap();
        let again = collect(&rx, "RD-AGAIN");
        let first_got = wait_for_text(&first, &["rc="], 5);
        std::thread::sleep(Duration::from_millis(300));
        // Controls: the reader is running, leads the terminal's session, is
        // in the foreground, ignores hangup, received a typed line, and is
        // waiting in its second read (it has written nothing for it yet).
        assert!(!ended(pid));
        assert_eq!(session(pid), pid);
        assert_eq!(pgrp(pid), foreground_group(pid), "in the foreground");
        assert!(ignores_hangup(pid));
        assert!(again.contains("RD-AGAIN"), "{again:?}");
        assert_eq!(first_got.trim(), "got[first] rc=0", "control: a typed line reaches the read");
        assert!(!second.exists(), "control: the second read is still waiting");
        let closed = close(pty, pid, &[], &[]);
        let second_got = wait_for_text(&second, &["rc="], 2);
        let _ = std::fs::remove_file(&first);
        let _ = std::fs::remove_file(&second);
        assert!(closed.took < Duration::from_millis(50), "dropping waited {:?}", closed.took);
        assert!(
            !second_got.contains("rc=0"),
            "closing delivered a line to the waiting read (it should see the terminal closed, or keep waiting): {second_got:?}"
        );
    }

    /// Records every read from the terminal, in raw mode so every byte
    /// arrives as it is sent (an end-of-input character too), until a read
    /// returns end-of-file or an error; then waits. Ignores hangup.
    const RECORDER: &str = r#"
import os, signal, sys, termios, time, tty
signal.signal(signal.SIGHUP, signal.SIG_IGN)
rec = open(sys.argv[1], "a", buffering=1)
tty.setraw(0)
lflag = termios.tcgetattr(0)[3]
rec.write("raw icanon=%d echo=%d\n" % (bool(lflag & termios.ICANON), bool(lflag & termios.ECHO)))
sys.stdout.write("RC" + "-PID=%d;END" % os.getpid() + "X\r\n")
sys.stdout.flush()
while True:
    try:
        b = os.read(0, 1024)
    except OSError as e:
        rec.write("err:%d\n" % e.errno)
        break
    if not b:
        rec.write("eof\n")
        break
    rec.write("data:%s\n" % b.hex())
time.sleep(30)
"#;

    /// Runs `RECORDER` as the terminal's only program, types "ab" (a
    /// control), closes the terminal, and returns the record of what it read
    /// up to 2 s after the close.
    fn record_reads_across_close() -> (Vec<String>, Duration) {
        let script = temp("recorder.py");
        std::fs::write(&script, RECORDER).unwrap();
        let rec = temp("recorder-log");
        let (pty, rx) = spawn(&["/usr/bin/env", "python3", script.to_str().unwrap(), rec.to_str().unwrap()]);
        let pid = marker(&collect(&rx, "ENDX"), "RC-PID");
        pty.write(b"ab").unwrap();
        let before = wait_for_text(&rec, &["data:6162"], 5);
        std::thread::sleep(Duration::from_millis(300));
        // Controls: the recorder runs, leads the session, is in the
        // foreground, ignores hangup, is in raw mode, and records typed bytes.
        assert!(!ended(pid));
        assert_eq!(session(pid), pid);
        assert_eq!(pgrp(pid), foreground_group(pid), "in the foreground");
        assert!(ignores_hangup(pid));
        assert!(before.contains("raw icanon=0 echo=0"), "{before:?}");
        assert!(before.lines().any(|l| l == "data:6162"), "control: typed bytes are recorded: {before:?}");
        let control_lines = before.lines().count();
        let closed = close(pty, pid, &[], &[]);
        let after = wait_for_text(&rec, &["eof", "err:"], 2);
        let _ = std::fs::remove_file(&script);
        let _ = std::fs::remove_file(&rec);
        (after.lines().skip(control_lines).map(str::to_string).collect(), closed.took)
    }

    #[test]
    fn dropping_sends_no_bytes_into_the_terminal() {
        let (after, took) = record_reads_across_close();
        assert!(took < Duration::from_millis(50), "dropping waited {took:?}");
        let typed: Vec<&String> = after.iter().filter(|l| l.starts_with("data:")).collect();
        assert!(typed.is_empty(), "closing sent bytes into the terminal (hex): {typed:?}; whole record after the close: {after:?}");
    }

    #[test]
    fn after_dropping_a_survivors_read_sees_the_terminal_closed() {
        // D53: a program that keeps running sees a closed terminal; its read
        // returns end-of-file or an error rather than blocking forever, and
        // without receiving anything first.
        let (after, _) = record_reads_across_close();
        assert!(
            after.iter().any(|l| l == "eof" || l.starts_with("err:")),
            "within 2 s of the close, a read should return end-of-file or an error instead of waiting: {after:?}"
        );
    }

    /// Starts `line` as a foreground job of an interactive bash, which
    /// ignores hangup if `shell_ignores_hangup`. The job prints FG-PID and
    /// PG (its process group). Checks the controls (the shell's hangup
    /// disposition; the job runs in this session, in the foreground, as a job
    /// of its own, doesn't ignore hangup, and leads its group or not, as
    /// `leader_alive` says) and returns the terminal, its output, the shell
    /// and the job's pid.
    fn foreground_job(
        line: &[u8],
        shell_ignores_hangup: bool,
        leader_alive: bool,
    ) -> (Arc<Pty>, mpsc::Receiver<Vec<u8>>, i32, i32) {
        let (pty, rx, shell) = interactive_shell();
        if shell_ignores_hangup {
            pty.write(b"trap '' HUP; printf 'TR%s\\n' -SET\n").unwrap();
            let _ = collect(&rx, "TR-SET");
        }
        pty.write(line).unwrap();
        let out = collect(&rx, "ENDX");
        let fg = marker(&out, "FG-PID");
        let group = marker(&out, "PG");
        std::thread::sleep(Duration::from_millis(300));
        assert_eq!(ignores_hangup(shell), shell_ignores_hangup, "control: the shell's hangup disposition");
        assert!(!ended(fg));
        assert_eq!(session(fg), shell);
        assert_eq!(pgrp(fg), group);
        assert_ne!(group, pgrp(shell), "a job of its own");
        assert_eq!(group, foreground_group(fg), "in the foreground");
        assert!(!ignores_hangup(fg));
        if leader_alive {
            assert_eq!(group, fg, "control: the job leads its own group");
        } else {
            assert_ne!(group, fg, "the job doesn't lead its group");
            assert!(
                stat(group).map_or(true, |s| s.0 == 'Z' || s.2 != group),
                "the group's leader has exited: {:?}",
                stat(group)
            );
        }
        (pty, rx, shell, fg)
    }

    #[test]
    fn dropping_ends_a_pipeline_whose_group_leader_has_exited_through_the_shell_passing_on_hangup() {
        // The shell doesn't ignore hangup, so it passes the hangup on to the
        // job's group. `true` leads the pipeline's process group and exits at
        // once; perl stays in that group.
        let (pty, _rx, shell, fg) = foreground_job(
            b"true | perl -e '$SIG{HUP} = q(DEFAULT); printf(qq(FG%s=%d;PG=%d;END%s\\n), q(-PID), $$, getpgrp(), q(X)); sleep 30'\n",
            false,
            false,
        );
        close(pty, shell, &[shell, fg], &[])
            .assert(&format!("pipeline program {fg}, whose group leader had exited, of a shell not ignoring hangup"));
    }

    #[test]
    fn dropping_leaves_the_foreground_program_of_a_shell_that_ignores_hangup_running_on_a_closed_terminal() {
        // The shell ignores hangup, so it passes none on, and the browser
        // sends none: the foreground program, leading its own group and not
        // ignoring hangup, keeps running. It types a line it reads (a
        // control), then waits in a second read, and records how each read
        // and a write after the last one end.
        let rec = temp("fg-of-ignoring-shell");
        let line = format!(
            "perl -e '$SIG{{HUP}} = q(DEFAULT); $| = 1; open(R, q(>>), $ARGV[0]) or die; select((select(R), $| = 1)[0]); \
             printf(qq(FG%s=%d;PG=%d;END%s\\n), q(-PID), $$, getpgrp(), q(X)); \
             while (1) {{ $n = sysread(STDIN, $b, 256); if (!defined $n) {{ print R qq(read=err:), $!+0, qq(\\n); last }} \
             if ($n == 0) {{ print R qq(read=eof\\n); last }} print R qq(read=data\\n) }} \
             print R (defined syswrite(STDOUT, q(x)) ? qq(write=ok\\n) : qq(write=err:) . ($!+0) . qq(\\n)); sleep 30' {r}\n",
            r = rec.display()
        );
        let (pty, _rx, shell, fg) = foreground_job(line.as_bytes(), true, true);
        // Control: a typed line reaches its read, and it is waiting in the
        // next one.
        pty.write(b"ab\n").unwrap();
        let before = wait_for_text(&rec, &["read=data"], 5);
        std::thread::sleep(Duration::from_millis(200));
        let before_now = std::fs::read_to_string(&rec).unwrap_or_default();
        assert_eq!(before_now, "read=data\n", "control: a typed line is read, and the next read waits: {before:?}");
        let closed = close(pty, shell, &[], &[shell, fg]);
        let got = std::fs::read_to_string(&rec).unwrap_or_default();
        let _ = std::fs::remove_file(&rec);
        closed.assert(&format!("foreground program {fg} of hangup-ignoring shell {shell}"));
        let after: Vec<&str> = got.lines().skip(1).collect();
        assert!(
            after.first().is_some_and(|l| *l == "read=eof" || l.starts_with("read=err:")),
            "the foreground program {fg} should see the terminal closed (its waiting read returns end-of-file or an error): {got:?}"
        );
        assert!(
            after.get(1).is_some_and(|l| l.starts_with("write=err:")),
            "the foreground program {fg} should see the terminal closed (a write fails): {got:?}"
        );
    }

    // After closing, the browser holds no thread, no file handle and no CPU
    // on behalf of the terminal (D53), even while a detached program from it
    // keeps running; that program's writes to the terminal fail.

    /// Threads and open file descriptors of this process.
    fn threads_and_fds() -> (usize, usize) {
        let count = |d| std::fs::read_dir(d).map_or(0, |r| r.count());
        (count("/proc/self/task"), count("/proc/self/fd"))
    }

    /// CPU time this process has used, in clock ticks (user + system).
    fn cpu_ticks() -> u64 {
        let s = std::fs::read_to_string("/proc/self/stat").unwrap();
        let f: Vec<&str> = s.rsplit_once(')').unwrap().1.split_whitespace().collect();
        f[11].parse::<u64>().unwrap() + f[12].parse::<u64>().unwrap()
    }

    /// Kills the survivors (and anything left in their sessions) however
    /// the test ends.
    struct Survivors(Vec<(i32, i32)>);

    impl Drop for Survivors {
        fn drop(&mut self) {
            for &(pid, sid) in &self.0 {
                unsafe { libc::kill(pid, libc::SIGKILL) };
                for p in in_session(sid) {
                    unsafe { libc::kill(p, libc::SIGKILL) };
                }
            }
        }
    }

    #[test]
    fn closing_terminals_leaves_no_threads_files_or_cpu_behind() {
        // Counts of threads, descriptors and CPU are per process, so this
        // runs alone in a child process of this test binary, where no other
        // test's threads run.
        const CHILD: &str = "PTY_TEST_RESOURCES_CHILD";
        let name = format!("{}::closing_terminals_leaves_no_threads_files_or_cpu_behind", module_path!().split_once("::").unwrap().1);
        if std::env::var_os(CHILD).is_none() {
            let out = std::process::Command::new(std::env::current_exe().unwrap())
                .args([name.as_str(), "--exact", "--test-threads=1", "--nocapture"])
                .env(CHILD, "1")
                .output()
                .unwrap();
            let text = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
            // Control: the child ran exactly this test.
            assert!(text.contains("1 passed") || text.contains("1 failed"), "the child didn't run the test: {text}");
            assert!(out.status.success(), "in the child process:\n{text}");
            return;
        }

        const CYCLES: usize = 5;
        // A warm-up terminal, so one-time set-up isn't counted.
        let (pty, _rx, shell) = interactive_shell();
        drop(Arc::try_unwrap(pty).ok().unwrap());
        let deadline = Instant::now() + Duration::from_secs(3);
        while !ended(shell) && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(50));
        }
        std::thread::sleep(Duration::from_millis(500));
        let base = threads_and_fds();

        let mut survivors = Survivors(Vec::new());
        let mut records = Vec::new();
        let mut after_each = Vec::new();
        for _ in 0..CYCLES {
            let (pty, rx, shell) = interactive_shell();
            let rec = temp("survivor");
            // A disowned job that ignores hangup and writes to the terminal
            // without pause, recording each write that fails.
            let cmd = format!(
                "bash -c 'trap \"\" HUP; printf \"SV%s=%s;END%s\\n\" -PID $$ X; \
                 while :; do if ! printf \"%04096d\" 0 2>/dev/null; then echo write-failed >> {r}; sleep 1; fi; done' & disown\n",
                r = rec.display()
            );
            pty.write(cmd.as_bytes()).unwrap();
            let sv = marker(&collect(&rx, "ENDX"), "SV-PID");
            survivors.0.push((sv, shell));
            std::thread::sleep(Duration::from_millis(200));
            // Controls: the survivor runs in this terminal's session, isn't
            // in the shell's group, ignores hangup, and has written to the
            // terminal (its marker arrived).
            assert!(!ended(sv));
            assert_eq!(session(sv), shell);
            assert_ne!(pgrp(sv), pgrp(shell));
            assert!(ignores_hangup(sv));
            let pty = Arc::try_unwrap(pty).ok().expect("the only reference");
            let start = Instant::now();
            drop(pty);
            let took = start.elapsed();
            assert!(took < Duration::from_millis(50), "dropping waited {took:?}");
            drop(rx);
            // Control that the hangup was sent: the shell ends.
            let deadline = Instant::now() + Duration::from_secs(3);
            while !ended(shell) && Instant::now() < deadline {
                std::thread::sleep(Duration::from_millis(50));
            }
            assert!(ended(shell), "control: the shell {shell} ends on close");
            // Settle: up to 2 s for counts to return to the baseline.
            let deadline = Instant::now() + Duration::from_secs(2);
            let mut now = threads_and_fds();
            while (now.0 > base.0 || now.1 > base.1) && Instant::now() < deadline {
                std::thread::sleep(Duration::from_millis(100));
                now = threads_and_fds();
            }
            after_each.push(now);
            records.push(rec);
        }
        // Idle CPU, with every survivor still running.
        std::thread::sleep(Duration::from_millis(300));
        let alive: Vec<i32> = survivors.0.iter().map(|s| s.0).filter(|&p| !ended(p)).collect();
        let t0 = cpu_ticks();
        let w0 = Instant::now();
        std::thread::sleep(Duration::from_millis(1500));
        let ticks = cpu_ticks() - t0;
        let idle = w0.elapsed();
        let per_sec = unsafe { libc::sysconf(libc::_SC_CLK_TCK) } as u64;
        let failed: Vec<String> = records.iter().map(|r| wait_for_text(r, &["write-failed"], 2)).collect();
        drop(survivors);
        for r in &records {
            let _ = std::fs::remove_file(r);
        }
        let last = *after_each.last().unwrap();
        eprintln!("baseline (threads, fds) {base:?}; after each close {after_each:?}; idle CPU {ticks}/{per_sec} s over {idle:?}");
        // Control: the survivors kept running (they were detached).
        assert_eq!(alive.len(), CYCLES, "control: every survivor still runs at the measurement");
        let mut problems = Vec::new();
        if last.0 >= base.0 + CYCLES {
            problems.push(format!(
                "threads grew with the closes: baseline {}, after each close {:?}",
                base.0,
                after_each.iter().map(|c| c.0).collect::<Vec<_>>()
            ));
        }
        if last.1 >= base.1 + CYCLES {
            problems.push(format!(
                "file descriptors grew with the closes: baseline {}, after each close {:?}",
                base.1,
                after_each.iter().map(|c| c.1).collect::<Vec<_>>()
            ));
        }
        let still_writing = failed.iter().filter(|t| !t.contains("write-failed")).count();
        if still_writing > 0 {
            problems.push(format!("{still_writing} of {CYCLES} survivors' writes to the closed terminal still succeed"));
        }
        // At most 0.1 s of CPU in 1.5 s while nothing is open.
        if ticks * 10 > per_sec {
            problems.push(format!("the process used {ticks}/{per_sec} s of CPU in {idle:?} with no terminal open"));
        }
        assert!(problems.is_empty(), "{}", problems.join("; "));
    }

    #[test]
    fn the_default_shell_starts() {
        let (pty, rx) = spawn_default();
        pty.write(b"echo default-$((1+1))\n").unwrap();
        assert!(collect(&rx, "default-2").contains("default-2"));
    }

    fn spawn_default() -> (Pty, mpsc::Receiver<Vec<u8>>) {
        let (tx, rx) = mpsc::channel();
        (Pty::spawn(None, 80, 24, move |b| { let _ = tx.send(b); }, || {}).unwrap(), rx)
    }

    #[test]
    fn a_large_write_to_a_program_not_reading_returns_at_once() {
        let (pty, _rx) = spawn(&["/bin/sh", "-c", "sleep 5"]);
        let start = Instant::now();
        pty.write(&vec![b'a'; 200 * 1024]).unwrap();
        assert!(start.elapsed() < Duration::from_millis(100));
    }

    #[test]
    fn output_pauses_until_acknowledged() {
        let (tx, rx) = mpsc::channel::<Vec<u8>>();
        let pty = Pty::spawn(Some(&["/bin/sh", "-c", "yes"]), 80, 24, move |b| { let _ = tx.send(b); }, || {}).unwrap();
        let read_for = |ms| {
            let mut n = 0;
            let end = Instant::now() + Duration::from_millis(ms);
            while let Ok(b) = rx.recv_timeout(end.saturating_duration_since(Instant::now())) {
                n += b.len();
            }
            n
        };
        let first = read_for(1000);
        assert!(first <= MAX_IN_FLIGHT + 16 * 1024, "{first}");
        assert!(read_for(300) == 0, "nothing more until acknowledged");
        pty.ack(first);
        assert!(read_for(500) > 0, "more after acknowledging");
    }
}
