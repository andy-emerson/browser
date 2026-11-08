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
//! Dropping a `Pty` ends everything the terminal was running: every process
//! in the shell's session, including background, disowned and hangup-ignoring
//! programs and ones in process groups of their own. They are hung up, then
//! killed if still running after a grace period. A program that left the
//! session (`setsid`) is not touched.

use std::io::{Read, Write};
use std::sync::mpsc;
use std::sync::{Arc, Condvar, Mutex};
use std::time::Duration;

use portable_pty::{native_pty_system, Child, CommandBuilder, MasterPty, PtySize};

/// Most output bytes sent to the view and not yet acknowledged.
pub const MAX_IN_FLIGHT: usize = 512 * 1024;

/// How long a hung-up session has to end before it is killed.
// A fixed timer, listed for later reconsideration.
const HANGUP_GRACE: Duration = Duration::from_millis(200);

/// Bytes in flight, and whether the shell has been dropped.
type Flow = Arc<(Mutex<(usize, bool)>, Condvar)>;

pub struct Pty {
    master: Box<dyn MasterPty + Send>,
    input: mpsc::Sender<Vec<u8>>,
    child: Option<Box<dyn Child + Send + Sync>>,
    /// The terminal's session: the shell leads it, so its ID is the shell's
    /// PID, recorded at spawn in case the shell exits first.
    session: Option<u32>,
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
    /// `on_output` receives everything the shell writes; each chunk counts
    /// as in flight until `ack`ed. `on_exit` is called once, after the last
    /// output, when the shell's side of the terminal closes.
    pub fn spawn(
        program: Option<&[&str]>,
        cols: u16,
        rows: u16,
        on_output: impl Fn(Vec<u8>) + Send + 'static,
        on_exit: impl FnOnce() + Send + 'static,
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
        let child = pair.slave.spawn_command(cmd).map_err(to_io)?;
        let session = child.process_id();
        drop(pair.slave);
        let mut reader = pair.master.try_clone_reader().map_err(to_io)?;
        let mut writer = pair.master.take_writer().map_err(to_io)?;

        let flow: Flow = Arc::new((Mutex::new((0, false)), Condvar::new()));
        let reader_flow = flow.clone();
        std::thread::spawn(move || {
            let mut buf = [0u8; 16 * 1024];
            loop {
                match reader.read(&mut buf) {
                    Ok(0) => break,
                    Ok(n) => {
                        on_output(buf[..n].to_vec());
                        let (lock, wake) = &*reader_flow;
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
            on_exit();
        });

        let (tx, rx) = mpsc::channel::<Vec<u8>>();
        std::thread::spawn(move || {
            for data in rx {
                if writer.write_all(&data).and_then(|_| writer.flush()).is_err() {
                    break;
                }
            }
        });

        Ok(Pty { master: pair.master, input: tx, child: Some(child), session, flow })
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
    // ends the writer thread.
    fn drop(&mut self) {
        // The reader stops waiting for acknowledgements.
        {
            let (lock, wake) = &*self.flow;
            if let Ok(mut state) = lock.lock() {
                state.1 = true;
            }
            wake.notify_all();
        }
        let Some(mut child) = self.child.take() else { return };
        let session = self.session;
        if let Some(session) = session {
            hang_up_session(session);
        }
        // Waiting happens off the browser's thread. The shell is not reaped
        // until the end, so its PID, the session's ID, can't be reused before.
        std::thread::spawn(move || {
            std::thread::sleep(HANGUP_GRACE);
            kill_session(session, &mut *child);
            let _ = child.wait();
        });
    }
}

/// Asks every process in the session to end (SIGHUP).
#[cfg(unix)]
fn hang_up_session(session: u32) {
    signal_session(session, libc::SIGHUP);
}

/// Kills every process still in the session, the shell included.
#[cfg(unix)]
fn kill_session(session: Option<u32>, _child: &mut (dyn Child + Send + Sync)) {
    if let Some(session) = session {
        signal_session(session, libc::SIGKILL);
    }
}

#[cfg(not(unix))]
fn hang_up_session(_session: u32) {}

#[cfg(not(unix))]
fn kill_session(_session: Option<u32>, child: &mut (dyn Child + Send + Sync)) {
    let _ = child.kill();
}

/// Sends `signal` to each process whose session is `session`.
#[cfg(unix)]
fn signal_session(session: u32, signal: i32) {
    let Ok(sid) = libc::pid_t::try_from(session) else { return };
    // SAFETY: getsid and kill have no memory-safety requirements.
    unsafe {
        if sid <= 1 || sid == libc::getsid(0) {
            return; // never this browser's own session
        }
        for pid in all_pids() {
            if pid > 1 && libc::getsid(pid) == sid {
                libc::kill(pid, signal);
            }
        }
    }
}

/// Every process ID on the system.
#[cfg(target_os = "linux")]
fn all_pids() -> Vec<libc::pid_t> {
    let Ok(dir) = std::fs::read_dir("/proc") else { return Vec::new() };
    dir.flatten().filter_map(|e| e.file_name().to_str()?.parse().ok()).collect()
}

/// Every process ID on the system.
#[cfg(target_os = "macos")]
fn all_pids() -> Vec<libc::pid_t> {
    // SAFETY: with a null buffer the call only returns the number of PIDs;
    // with a buffer it writes at most `buffersize` bytes into it.
    unsafe {
        let count = libc::proc_listallpids(std::ptr::null_mut(), 0);
        if count <= 0 {
            return Vec::new();
        }
        // Room for processes started between the two calls.
        let mut pids: Vec<libc::pid_t> = vec![0; count as usize + 64];
        let bytes = (pids.len() * std::mem::size_of::<libc::pid_t>()) as libc::c_int;
        let n = libc::proc_listallpids(pids.as_mut_ptr().cast(), bytes);
        pids.truncate(n.max(0) as usize);
        pids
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

    #[test]
    fn dropping_ends_a_program_that_ignores_hangup() {
        let (exit_tx, exit_rx) = mpsc::channel();
        let pty = Pty::spawn(Some(&["/bin/sh", "-c", "trap '' HUP; sleep 30"]), 80, 24, |_| {}, move || {
            let _ = exit_tx.send(());
        })
        .unwrap();
        std::thread::sleep(Duration::from_millis(300));
        let start = Instant::now();
        drop(pty);
        assert!(start.elapsed() < Duration::from_millis(50), "dropping doesn't wait");
        assert!(exit_rx.recv_timeout(Duration::from_secs(3)).is_ok());
    }

    /// True once `pid` has ended (gone, or a zombie nobody has reaped yet).
    fn ended(pid: i32) -> bool {
        match std::fs::read_to_string(format!("/proc/{pid}/stat")) {
            Err(_) => true,
            Ok(stat) => stat.rsplit(')').next().map_or(false, |rest| rest.trim_start().starts_with('Z')),
        }
    }

    #[test]
    fn dropping_ends_a_foreground_program_that_ignores_hangup() {
        // An interactive shell with job control runs the program in its own
        // process group, in the foreground.
        let (pty, rx) = spawn(&["/bin/bash", "--norc", "--noprofile", "-i"]);
        // The marker is built by printf, so the echoed command line can't match it.
        pty.write(b"sh -c 'trap \"\" HUP; printf \"FG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30'\n").unwrap();
        let out = collect(&rx, "ENDX");
        let tail = &out[out.rfind("FG-PID=").expect("the program started") + 7..];
        let pid: i32 = tail.chars().take_while(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap();
        std::thread::sleep(Duration::from_millis(300));
        assert!(!ended(pid));
        drop(pty);
        let deadline = Instant::now() + Duration::from_secs(3);
        while !ended(pid) && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(50));
        }
        let survived = !ended(pid);
        if survived {
            unsafe { libc::kill(pid, libc::SIGKILL) };
        }
        assert!(!survived, "the foreground program {pid} kept running after the terminal was closed");
    }

    // Closing a terminal ends its whole session: every process whose
    // session is the shell's. A program that called setsid has left the
    // session and is out of scope; nothing here starts one.

    /// The fields of /proc/<pid>/stat after the command name: state, ppid,
    /// pgrp, session, tty_nr, tpgid (the terminal's foreground group).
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

    /// Closes the terminal and returns what is still running 3 s later: any
    /// of `pids`, or anything else in the terminal's session. Survivors are
    /// killed before returning. Asserts that dropping didn't wait.
    fn close(pty: Arc<Pty>, shell: i32, pids: &[i32]) -> Vec<i32> {
        let pty = Arc::try_unwrap(pty).ok().expect("the only reference");
        let start = Instant::now();
        drop(pty);
        let took = start.elapsed();
        let survivors = || {
            let mut s: Vec<i32> = pids.iter().copied().filter(|&p| !ended(p)).collect();
            for p in in_session(shell) {
                if !s.contains(&p) {
                    s.push(p);
                }
            }
            s
        };
        let deadline = Instant::now() + Duration::from_secs(3);
        while !survivors().is_empty() && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(50));
        }
        let left = survivors();
        for &p in &left {
            unsafe { libc::kill(p, libc::SIGKILL) };
        }
        assert!(took < Duration::from_millis(50), "dropping waited {took:?}");
        left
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
        let left = close(pty, shell, &[shell, job]);
        assert!(left.is_empty(), "still running after the terminal was closed: {left:?} (job {job})");
    }

    #[test]
    fn dropping_ends_a_background_job_that_ignores_hangup() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'trap \"\" HUP; printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n").unwrap();
        let job = marker(&collect(&rx, "ENDX"), "BG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: a running background job that ignores hangup.
        assert!(!ended(job));
        assert_eq!(session(job), session(shell));
        assert_ne!(pgrp(job), pgrp(shell), "a job of its own");
        assert_ne!(pgrp(job), foreground_group(job), "in the background");
        assert!(ignores_hangup(job));
        let left = close(pty, shell, &[shell, job]);
        assert!(left.is_empty(), "still running after the terminal was closed: {left:?} (job {job})");
    }

    #[test]
    fn dropping_ends_a_disowned_job() {
        let (pty, rx, shell) = interactive_shell();
        pty.write(b"sh -c 'printf \"BG%s=%s;END%s\\n\" -PID $$ X; exec sleep 30' &\n").unwrap();
        let job = marker(&collect(&rx, "ENDX"), "BG-PID");
        pty.write(b"jobs; printf 'END%s\\n' Y\n").unwrap();
        let before = collect(&rx, "ENDY");
        pty.write(b"disown -a; jobs; printf 'END%s\\n' Z\n").unwrap();
        let after = collect(&rx, "ENDZ");
        std::thread::sleep(Duration::from_millis(300));
        // Control: it was a job, the shell no longer lists it, and it runs on
        // in this terminal's session.
        assert!(before.contains("Running"), "{before:?}");
        assert!(!after.contains("Running"), "{after:?}");
        assert!(!ended(job));
        assert_eq!(session(job), session(shell));
        let left = close(pty, shell, &[shell, job]);
        assert!(left.is_empty(), "still running after the terminal was closed: {left:?} (disowned job {job})");
    }

    #[test]
    fn dropping_ends_a_program_that_started_its_own_process_group() {
        let (pty, rx, shell) = interactive_shell();
        // A foreground program whose child moves to a new process group
        // (setpgid, not setsid) and waits.
        pty.write(
            b"perl -e 'if (!fork) { setpgrp(0, 0); printf(\"OG%s=%d;END%s\\n\", \"-PID\", $$, \"X\"); sleep 30; exit } wait'\n",
        )
        .unwrap();
        let own = marker(&collect(&rx, "ENDX"), "OG-PID");
        std::thread::sleep(Duration::from_millis(300));
        // Control: running in this terminal's session, leading a group that
        // is neither the shell's nor the foreground one.
        assert!(!ended(own));
        assert_eq!(session(own), session(shell));
        assert_eq!(pgrp(own), own);
        assert_ne!(pgrp(own), pgrp(shell));
        assert_ne!(pgrp(own), foreground_group(own));
        assert_ne!(pgrp(own), pgrp(stat(own).unwrap().1), "not its parent's group");
        let left = close(pty, shell, &[shell, own]);
        assert!(left.is_empty(), "still running after the terminal was closed: {left:?} (own group {own})");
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
