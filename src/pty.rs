//! A shell in a pseudo-terminal (WHY.md D11), via portable-pty.
//!
//! Output is read on a background thread and handed to a callback; the
//! browser forwards it to the terminal view. Input and resizes come from the
//! terminal view through validated messages. Dropping a `Pty` ends the shell.

use std::io::{Read, Write};
use std::sync::{Arc, Mutex};

use portable_pty::{native_pty_system, Child, CommandBuilder, MasterPty, PtySize};

pub struct Pty {
    master: Box<dyn MasterPty + Send>,
    writer: Mutex<Box<dyn Write + Send>>,
    child: Arc<Mutex<Box<dyn Child + Send + Sync>>>,
}

fn size(cols: u16, rows: u16) -> PtySize {
    PtySize { rows, cols, pixel_width: 0, pixel_height: 0 }
}

impl Pty {
    /// Starts a shell. `program` is `None` for the user's default shell (as
    /// a login shell), or a program and arguments for tests.
    ///
    /// `on_output` receives everything the shell writes; `on_exit` is called
    /// once, after the last output, when the shell ends.
    pub fn spawn(
        program: Option<&[&str]>,
        cols: u16,
        rows: u16,
        on_output: impl Fn(Vec<u8>) + Send + 'static,
        on_exit: impl FnOnce() + Send + 'static,
    ) -> std::io::Result<Pty> {
        let to_io = |e: anyhow::Error| std::io::Error::other(e.to_string());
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
        drop(pair.slave);
        let mut reader = pair.master.try_clone_reader().map_err(to_io)?;
        let writer = pair.master.take_writer().map_err(to_io)?;
        std::thread::spawn(move || {
            let mut buf = [0u8; 16 * 1024];
            loop {
                match reader.read(&mut buf) {
                    Ok(0) | Err(_) => break,
                    Ok(n) => on_output(buf[..n].to_vec()),
                }
            }
            on_exit();
        });
        Ok(Pty { master: pair.master, writer: Mutex::new(writer), child: Arc::new(Mutex::new(child)) })
    }

    pub fn write(&self, data: &[u8]) -> std::io::Result<()> {
        let mut w = self.writer.lock().expect("writer lock");
        w.write_all(data)?;
        w.flush()
    }

    pub fn resize(&self, cols: u16, rows: u16) {
        let _ = self.master.resize(size(cols, rows));
    }
}

impl Drop for Pty {
    fn drop(&mut self) {
        if let Ok(mut child) = self.child.lock() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::mpsc;
    use std::time::Duration;

    fn collect(rx: &mpsc::Receiver<Vec<u8>>, until: &str) -> String {
        let mut out = String::new();
        let deadline = std::time::Instant::now() + Duration::from_secs(10);
        while std::time::Instant::now() < deadline && !out.contains(until) {
            if let Ok(chunk) = rx.recv_timeout(Duration::from_millis(100)) {
                out.push_str(&String::from_utf8_lossy(&chunk));
            }
        }
        out
    }

    #[test]
    fn input_reaches_the_shell_and_output_comes_back() {
        let (tx, rx) = mpsc::channel();
        let pty = Pty::spawn(Some(&["/bin/sh"]), 80, 24, move |b| { let _ = tx.send(b); }, || {}).unwrap();
        pty.write(b"echo round-$((20+3))-trip\n").unwrap();
        assert!(collect(&rx, "round-23-trip").contains("round-23-trip"));
    }

    #[test]
    fn resizing_reaches_the_shell() {
        let (tx, rx) = mpsc::channel();
        let pty = Pty::spawn(Some(&["/bin/sh"]), 80, 24, move |b| { let _ = tx.send(b); }, || {}).unwrap();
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
    fn the_default_shell_starts() {
        let (tx, rx) = mpsc::channel();
        let pty = Pty::spawn(None, 80, 24, move |b| { let _ = tx.send(b); }, || {}).unwrap();
        pty.write(b"echo default-$((1+1))\n").unwrap();
        assert!(collect(&rx, "default-2").contains("default-2"));
    }
}
