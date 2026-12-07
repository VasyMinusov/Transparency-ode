#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use tauri::{Manager, RunEvent, State};

/// Состояние backend-процесса: выбранный порт и дочерний процесс.
#[derive(Default)]
struct BackendState {
    port: Mutex<Option<u16>>,
    child: Mutex<Option<Child>>,
}

/// Проверка доступности FastAPI на выбранном порту.
#[tauri::command]
async fn backend_status(state: State<'_, BackendState>) -> Result<String, String> {
    let port = {
        let guard = state
            .port
            .lock()
            .map_err(|_| "состояние backend повреждено")?;
        *guard
    }
    .ok_or("backend не запущен")?;
    let resp = reqwest::get(format!("http://127.0.0.1:{port}/health"))
        .await
        .map_err(|e| format!("backend недоступен: {e}"))?;
    Ok(format!("{}", resp.status()))
}

/// Базовый URL запущенного backend для фронтенда. `None` — ещё не запущен.
#[tauri::command]
fn backend_url(state: State<'_, BackendState>) -> Option<String> {
    state
        .port
        .lock()
        .ok()
        .and_then(|port| *port)
        .map(|port| format!("http://127.0.0.1:{port}"))
}

const KEYRING_SERVICE: &str = "kod-prozrachnosti";
const KEYRING_USER: &str = "api-token";

fn token_entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new(KEYRING_SERVICE, KEYRING_USER)
        .map_err(|e| format!("защищённое хранилище ОС недоступно: {e}"))
}

/// Сохранить токен API в хранилище ОС (Keychain / Credential Manager / Secret Service).
#[tauri::command]
fn save_api_token(token: String) -> Result<String, String> {
    let value = token.trim();
    if value.is_empty() {
        return Err("токен пуст".into());
    }
    token_entry()?
        .set_password(value)
        .map_err(|e| format!("не удалось сохранить токен: {e}"))?;
    Ok("Токен сохранён в защищённом хранилище ОС".into())
}

/// Прочитать токен API из хранилища ОС. `None` — токен не задан.
#[tauri::command]
fn load_api_token() -> Result<Option<String>, String> {
    match token_entry()?.get_password() {
        Ok(value) => Ok(Some(value)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => Err(format!("не удалось прочитать токен: {e}")),
    }
}

/// Удалить токен API из хранилища ОС.
#[tauri::command]
fn clear_api_token() -> Result<(), String> {
    match token_entry()?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(format!("не удалось удалить токен: {e}")),
    }
}

fn free_port() -> Result<u16, String> {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|address| address.port())
        .map_err(|e| format!("не удалось выбрать свободный порт: {e}"))
}

/// Путь к упакованному sidecar рядом с исполняемым файлом приложения.
///
/// Windows/macOS/AppImage кладут externalBin рядом с основным бинарником;
/// deb/rpm — в `/usr/bin`, поэтому дополнительно ищем sidecar в `PATH`.
fn sidecar_path() -> Option<PathBuf> {
    let name = format!("transparency-api{}", std::env::consts::EXE_SUFFIX);
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let candidate = dir.join(&name);
            if candidate.is_file() {
                return Some(candidate);
            }
        }
    }
    std::env::var_os("PATH").and_then(|paths| {
        std::env::split_paths(&paths)
            .map(|dir| dir.join(&name))
            .find(|candidate| candidate.is_file())
    })
}

fn spawn_sidecar(state: &BackendState, path: &Path, data_dir: &Path) -> Result<u16, String> {
    std::fs::create_dir_all(data_dir)
        .map_err(|e| format!("не удалось создать каталог данных: {e}"))?;
    let port = free_port()?;
    let db_path = data_dir.join("transparency.db");
    let db_url = format!(
        "sqlite+aiosqlite:///{}",
        db_path.to_string_lossy().replace('\\', "/")
    );

    let mut command = Command::new(path);
    command
        .arg("--host")
        .arg("127.0.0.1")
        .arg("--port")
        .arg(port.to_string())
        .env("APP_DATABASE_URL", db_url)
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    // PyInstaller onefile запускает дочерний процесс: на Unix кладём его
    // в отдельную группу, чтобы сигнал завершения дошёл до обоих процессов.
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        command.process_group(0);
    }
    let child = command
        .spawn()
        .map_err(|e| format!("не удалось запустить sidecar: {e}"))?;

    *state
        .child
        .lock()
        .map_err(|_| "состояние backend повреждено")? = Some(child);
    *state
        .port
        .lock()
        .map_err(|_| "состояние backend повреждено")? = Some(port);
    Ok(port)
}

/// Запуск backend: сначала sidecar рядом с приложением, затем dev-fallback через uv.
#[tauri::command]
fn start_backend(app: tauri::AppHandle, state: State<'_, BackendState>) -> Result<String, String> {
    if state
        .port
        .lock()
        .map(|port| port.is_some())
        .unwrap_or(false)
    {
        return Ok("backend уже запускается…".into());
    }
    if let Some(path) = sidecar_path() {
        let data_dir = app
            .path()
            .app_data_dir()
            .map_err(|e| format!("не удалось определить каталог данных: {e}"))?;
        let port = spawn_sidecar(&state, &path, &data_dir)?;
        return Ok(format!("backend запускается на порту {port}…"));
    }

    let candidates = [
        "../transparency-api",
        "../../transparency-api",
        "../backend",
        "../../backend",
    ];
    let dir = candidates
        .iter()
        .map(Path::new)
        .find(|p| p.is_dir())
        .ok_or("не найдена директория backend (transparency-api) рядом с клиентом")?;

    Command::new("uv")
        .args(["run", "uvicorn", "app.main:app", "--port", "8000"])
        .current_dir(dir)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("не удалось запустить backend (нужен uv в PATH): {e}"))?;
    Ok("backend запускается…".into())
}

/// Остановить sidecar вместе с дочерними процессами onefile-загрузчика.
fn stop_sidecar(mut child: Child) {
    #[cfg(unix)]
    {
        // Отрицательный PID в kill означает группу процессов.
        let _ = Command::new("kill")
            .args(["-TERM", "--", &format!("-{}", child.id())])
            .status();
    }
    #[cfg(windows)]
    {
        let _ = Command::new("taskkill")
            .args(["/PID", &child.id().to_string(), "/T", "/F"])
            .status();
    }
    let _ = child.wait();
}

fn stop_backend(app: &tauri::AppHandle) {
    if let Some(child) = app
        .state::<BackendState>()
        .child
        .lock()
        .ok()
        .and_then(|mut child| child.take())
    {
        stop_sidecar(child);
    }
}

fn main() {
    let app = tauri::Builder::default()
        .manage(BackendState::default())
        .setup(|app| {
            // В упакованном приложении sidecar стартует автоматически.
            if let Some(path) = sidecar_path() {
                let data_dir = app
                    .path()
                    .app_data_dir()
                    .map_err(|e| format!("не удалось определить каталог данных: {e}"))?;
                let state = app.state::<BackendState>();
                if let Err(error) = spawn_sidecar(&state, &path, &data_dir) {
                    eprintln!("sidecar не запущен: {error}");
                }
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            backend_status,
            backend_url,
            start_backend,
            save_api_token,
            load_api_token,
            clear_api_token
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application");

    // Ctrl+C / SIGTERM: закрыть окно штатно и остановить sidecar.
    let signal_handle = app.handle().clone();
    let _ = ctrlc::set_handler(move || {
        stop_backend(&signal_handle);
        std::process::exit(0);
    });

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            stop_backend(app_handle);
        }
    });
}
