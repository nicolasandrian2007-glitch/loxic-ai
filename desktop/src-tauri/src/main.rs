// The window of LOXIC.AI. Everything the app does is in the Python backend, which this starts.
// The pages it shows get no access to this program: there are no commands and no capabilities.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::path::Path;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::{Arc, Mutex};

use tauri::webview::NewWindowResponse;
use tauri::{Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

const NO_CONSOLE: u32 = 0x0800_0000;

/// While this is kept, the backend runs. It stops by itself when the pipe closes, which Windows
/// also does if this program crashes.
struct Backend(#[allow(dead_code)] ChildStdin, #[allow(dead_code)] Child);

fn main() {
    tauri::Builder::default()
        // First: a second start only shows the window that is already open.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .setup(|app| {
            let runtime = app.path().resource_dir()?.join("runtime");
            let data = app.path().app_local_data_dir()?.join("data");
            // The backend's address, once it is known: the only site this window may show.
            let home: Arc<Mutex<Option<Url>>> = Arc::default();
            let window = open_window(app, home.clone())?;
            match start_backend(&runtime, &data) {
                Ok((backend, output)) => {
                    app.manage(backend);
                    std::thread::spawn(move || show_app(&window, output, &home));
                }
                Err(error) => show_failure(&window, &error.to_string()),
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("the window could not be opened");
}

fn open_window(app: &tauri::App, home: Arc<Mutex<Option<Url>>>) -> tauri::Result<WebviewWindow> {
    WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
        .title("LOXIC.AI")
        .inner_size(1280.0, 860.0)
        .min_inner_size(420.0, 480.0)
        .on_navigation(move |url| {
            let ours = home.lock().unwrap();
            url.host_str() == Some("tauri.localhost") || ours.as_ref().is_some_and(|home| home.origin() == url.origin())
        })
        // Links to papers and services open in the user's own browser.
        .on_new_window(|url, _| {
            if matches!(url.scheme(), "http" | "https") {
                open_in_browser(&url);
            }
            NewWindowResponse::Deny
        })
        .build()
}

#[link(name = "shell32")]
extern "system" {
    fn ShellExecuteW(window: isize, action: *const u16, target: *const u16, arguments: *const u16, folder: *const u16, show: i32) -> isize;
}

/// Only call this with web addresses: Windows would also start programs this way.
fn open_in_browser(url: &Url) {
    let wide = |text: &str| text.encode_utf16().chain([0]).collect::<Vec<u16>>();
    let (action, target) = (wide("open"), wide(url.as_str()));
    let show_normal = 1;
    // Both texts end with a zero and live until the call is over.
    unsafe { ShellExecuteW(0, action.as_ptr(), target.as_ptr(), std::ptr::null(), std::ptr::null(), show_normal) };
}

fn start_backend(runtime: &Path, data: &Path) -> std::io::Result<(Backend, ChildStdout)> {
    let mut child = Command::new(runtime.join("python").join("python.exe"))
        .args(["-m", "app.desktop"])
        .arg(runtime.join("web"))
        .env("LOXIC_DATA_DIR", data)
        .current_dir(runtime.join("backend"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .creation_flags(NO_CONSOLE)
        .spawn()?;
    let (input, output) = (child.stdin.take().unwrap(), child.stdout.take().unwrap());
    Ok((Backend(input, child), output))
}

/// Waits for the first line of the backend, which is its address, and goes there.
fn show_app(window: &WebviewWindow, output: ChildStdout, home: &Mutex<Option<Url>>) {
    let mut lines = BufReader::new(output);
    let mut line = String::new();
    let _ = lines.read_line(&mut line);
    match Url::parse(line.trim()) {
        Ok(url) => {
            *home.lock().unwrap() = Some(url.clone());
            let _ = window.navigate(url);
            // Keeps the pipe open, so the backend never fails on writing to it.
            let _ = std::io::copy(&mut lines, &mut std::io::sink());
        }
        Err(_) => show_failure(window, "loxic.log"),
    }
}

fn show_failure(window: &WebviewWindow, detail: &str) {
    let text = format!("LOXIC.AI gagal dibuka. Mulai ulang komputer, atau pasang ulang LOXIC.AI. ({detail})");
    let _ = window.eval(format!("document.querySelector('p').textContent = {text:?}"));
}
