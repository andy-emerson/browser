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
//! Dropping a `Pty` hangs the terminal up, as closing a desktop terminal's
//! window does (D53): the shell, which leads the terminal's session, and the
//! terminal's foreground process group get the hangup signal, and the shell
//! passes it on to its jobs. Each program can tidy up before it ends. Nothing
//! is killed afterwards, so a program the user detached (disowned, or
//! ignoring hangup) keeps running. Nothing outside the session is signalled.
//!
//! A waiter thread reports when the shell ends, and how.

use std::io::{Read, Write};
use std::sync::mpsc;
use std::sync::{Arc, Condvar, Mutex, PoisonError};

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

pub struct Pty {
    master: Box<dyn MasterPty + Send>,
    input: mpsc::Sender<Vec<u8>>,
    /// The shell's PID, which is also the terminal's session's ID (the shell
    /// leads it), until the shell has ended. It is held while the terminal
    /// is hung up and cleared before the shell is reaped, so a PID that may
    /// have been reused is never signalled.
    shell: Arc<Mutex<Option<u32>>>,
    flow: Flow,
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
        let mut child = pair.slave.spawn_command(cmd).map_err(to_io)?;
        drop(pair.slave);
        let mut reader = pair.master.try_clone_reader().map_err(to_io)?;
        let mut writer = pair.master.take_writer().map_err(to_io)?;

        let pid = child.process_id();
        let shell = Arc::new(Mutex::new(pid));
        let waiter_shell = shell.clone();
        std::thread::spawn(move || {
            if let Some(pid) = pid {
                wait_until_ended(pid);
            }
            // From here the shell is never signalled, so it can be reaped.
            *waiter_shell.lock().unwrap_or_else(PoisonError::into_inner) = None;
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
            loop {
                match reader.read(&mut buf) {
                    Ok(0) => break,
                    Ok(n) => {
                        let (lock, wake) = &*reader_flow;
                        if lock.lock().expect("flow lock").1 {
                            // Closed: a program still running has no view to write to.
                            continue;
                        }
                        on_output(buf[..n].to_vec());
                        let mut state = lock.lock().expect("flow lock");
                        state.0 += n;
                        while state.0 > MAX_IN_FLIGHT && !state.1 {
                            state = wake.wait(state).expect("flow lock");
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
                    Err(_) => break,
                }
            }
        });

        let (tx, rx) = mpsc::channel::<Vec<u8>>();
        std::thread::spawn(move || {
            for data in rx {
                if writer.write_all(&data).and_then(|_| writer.flush()).is_err() {
                    break;
                }
            }
        });

        Ok(Pty { master: pair.master, input: tx, shell, flow })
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
    // The input channel closes when `input` is dropped after this, which
    // ends the writer thread. Nothing here waits.
    fn drop(&mut self) {
        // The reader stops waiting for acknowledgements and passing on output.
        {
            let (lock, wake) = &*self.flow;
            if let Ok(mut state) = lock.lock() {
                state.1 = true;
            }
            wake.notify_all();
        }
        let shell = self.shell.lock().unwrap_or_else(PoisonError::into_inner);
        if let Some(pid) = *shell {
            hang_up(pid, &*self.master);
        }
    }
}

/// Hangs up the terminal whose session the shell `shell` leads: the hangup
/// signal to the shell and to the terminal's foreground process group.
/// Nothing outside that session is signalled.
#[cfg(unix)]
fn hang_up(shell: u32, master: &dyn MasterPty) {
    let Ok(session) = libc::pid_t::try_from(shell) else { return };
    // SAFETY: getsid, getpgrp and kill have no memory-safety requirements.
    unsafe {
        // The shell leads its own session, never the browser's.
        if session <= 1 || libc::getsid(session) != session || session == libc::getsid(0) {
            return;
        }
        // Read first: once the shell ends, the terminal has no foreground group.
        let foreground = master
            .process_group_leader()
            .filter(|&group| group > 1 && group != libc::getpgrp() && libc::getsid(group) == session);
        libc::kill(session, libc::SIGHUP);
        if let Some(group) = foreground {
            libc::kill(-group, libc::SIGHUP);
        }
    }
}

/// Returns once the shell `shell` has ended, without reaping it, so its PID
/// can't be reused until it is reaped.
#[cfg(unix)]
fn wait_until_ended(shell: u32) {
    loop {
        // SAFETY: waitid writes only into `info`, which it is given whole.
        let done = unsafe {
            let mut info: libc::siginfo_t = std::mem::zeroed();
            libc::waitid(libc::P_PID, shell, &mut info, libc::WEXITED | libc::WNOWAIT) == 0
        };
        if done || std::io::Error::last_os_error().kind() != std::io::ErrorKind::Interrupted {
            return;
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

    // Closing a terminal hangs up, as closing a desktop terminal's window
    // does (D53): the shell, which leads the terminal's session, and the
    // foreground program get the hangup signal, and the shell passes it on to
    // its jobs. Nothing is killed afterwards, so a program that ignores
    // hangup, or that no hangup reaches, keeps running. Nothing outside the
    // session is signalled.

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
    fn dropping_leaves_a_shell_that_ignores_hangup_running() {
        // No job control: a non-interactive sh that ignores hangup leads the
        // session and its process group is the foreground one. A child in
        // that group resets hangup to the default.
        let (pty, rx) = spawn(&[
            "/bin/sh",
            "-c",
            "trap '' HUP; printf 'SH%s=%s;RDY%s\\n' -PID $$ X; \
             perl -e '$SIG{HUP} = q(DEFAULT); printf(qq(FG%s=%d;END%s\\n), q(-PID), $$, q(X)); sleep 30' & \
             exec sleep 30",
        ]);
        let out = collect(&rx, "ENDX");
        let leader = marker(&out, "SH-PID");
        let child = marker(&out, "FG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: the leader ignores hangup; the child, in the foreground
        // group of the same session, doesn't.
        assert!(!ended(leader) && !ended(child));
        assert_eq!(session(leader), leader, "leads the terminal's session");
        assert_eq!(session(child), leader);
        assert_eq!(pgrp(child), foreground_group(child), "in the foreground");
        assert!(ignores_hangup(leader));
        assert!(!ignores_hangup(child));
        // Control that the hangup was sent: the foreground child ends.
        close(pty, leader, &[child], &[leader]).assert(&format!("hangup-ignoring session leader {leader}"));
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
