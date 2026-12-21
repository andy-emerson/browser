//! macOS helper processes (GPU, renderer, plugin, alerts): load the framework, run the subprocess.
#[cfg(target_os = "macos")]
fn main() {
    use cef::*;
    let args = args::Args::new();
    let loader = library_loader::LibraryLoader::new(&std::env::current_exe().unwrap(), true);
    assert!(loader.load());
    let _ = api_hash(sys::CEF_API_VERSION_LAST, 0);
    let code = execute_process(Some(args.as_main_args()), None::<&mut App>, std::ptr::null_mut());
    std::process::exit(code);
}

#[cfg(not(target_os = "macos"))]
fn main() {}
