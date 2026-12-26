# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Dashboard — CPU, GPU, RAM, ventilateurs, stockage, réseau et connexions en direct.

Local, plus une lecture GitHub Latest optionnelle (pas de téléchargement)."""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from pathlib import Path

_HOST_DIR = Path(__file__).resolve().parent
if str(_HOST_DIR) not in sys.path:
    sys.path.insert(0, str(_HOST_DIR))

import trusted_env

# Before webview (.NET, OpenSSL): variables any program of the session can set must not choose
# what this administrator process loads. The built exe already did it (pyi_rth_trusted_env.py).
trusted_env.apply()

import webview

import about_info
import battery
import blackbox
import connmon
import cpu
import diagnostic
import disk_sensors
import drives
import gpu
import guard
import lhm
import memory
import net
import procs
import release_notice
import shell_open
import sysinfo
import test_build
import admin_folders
from webview_guard import apply_webview_settings, install_ui_guard
from window_chrome import WINDOW_API, WindowChromeMixin, create_tool_window

_TEMP_KINDS = frozenset({"fixed", "removable"})
_LHM_WAIT_S = 10.0

MIN_SIZE = (720, 520)


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _HOST_DIR.parent


def bundle_dir() -> Path | None:
    """Files packed inside Dashboard.exe, or None when running from sources."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
    return None


def ui_dir() -> Path:
    # The exe only trusts its own UI. A ui\ folder next to it is ignored: its scripts
    # would run with the admin bridge.
    packed = bundle_dir()
    if packed is not None:
        return packed / "ui"
    return app_dir() / "ui"


def data_dir() -> Path:
    # Same rule as the UI: the exe reads only the databases it carries.
    packed = bundle_dir()
    if packed is not None:
        return packed / "data"
    return app_dir() / "data"


def lhm_dir() -> Path:
    # Same rule as the UI: the exe loads only the DLLs it carries.
    packed = bundle_dir()
    if packed is not None:
        return packed / "bin"
    return app_dir() / "bin"


def lhm_hash_file() -> Path:
    packed = bundle_dir()
    base = packed if packed is not None else app_dir()
    return base / "tools" / "lhm-hashes.txt"


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


def webview_storage_dir() -> Path:
    """WebView2 profile folder, chosen by the real elevation of this process.

    Not elevated: %LOCALAPPDATA%. Elevated: %ProgramData%, in folders only
    administrators can change (see admin_folders). Never the program folder
    (WebView2 runs without admin rights and cannot write there), never %TEMP%.
    """
    try:
        if is_admin():
            return admin_folders.elevated_profile_dir()
        return admin_folders.user_profile_dir(_local_appdata())
    except admin_folders.FolderError as exc:
        _startup_error(f"WebView2 data folder refused: {exc}")
        raise SystemExit(1) from None


def blacklist_path() -> Path:
    """Imported blocklist: %LOCALAPPDATA%, or the protected folder when elevated."""
    return admin_folders.dashboard_data_dir() / "blacklist.txt"


def prepare_admin_data() -> None:
    """Elevated: check the protected data folder, and copy a blocklist imported earlier.

    Older versions, elevated too, wrote the blocklist in %LOCALAPPDATA%. It is read
    once (a marker file records it), refusing any link or junction on the way; that
    file is left as it is. The "(Test)" variant starts empty: nothing is copied.
    """
    if not is_admin():
        return
    try:
        target = blacklist_path()
        if test_build.is_test_build():
            return
        marker = target.with_name("blacklist-copied")
        if marker.exists():
            return
        data = admin_folders.read_file_no_link(
            _local_appdata(), ("Mr-Aurevo-X", "Dashboard", "blacklist.txt"), guard.BLACKLIST_MAX_BYTES)
        if data and not target.exists():
            admin_folders.write_protected_file(target, data)
        admin_folders.write_protected_file(marker, b"")
    except admin_folders.FolderError as exc:
        _startup_error(f"Dashboard data folder refused: {exc}")
        raise SystemExit(1) from None


def _startup_error(text: str) -> None:
    # The exe has no console: show why it stops.
    try:
        ctypes.windll.user32.MessageBoxW(None, text, "Dashboard", 0x10)
    except (AttributeError, OSError):
        pass


def keep_webview_profile_on_close(edge=None) -> None:
    """Elevated: close WebView2 without pywebview deleting its profile folder.

    In private mode pywebview 6.2.1 ends EdgeChrome.clear_user_data() (called when
    the window closes) with shutil.rmtree(user data folder). Elevated, that folder
    is the WebView2 leaf in %ProgramData%, which the user can write to (WebView2
    runs without the admin rights): a junction swapped in during the walk would
    turn that delete into an admin delete elsewhere. So the elevated Dashboard
    only closes the control and waits for its process, as pywebview does, and
    deletes nothing; WebView2 runs InPrivate (nothing kept there).
    """
    if edge is None:
        import webview.platforms.edgechromium as edge
    if getattr(edge.EdgeChrome.clear_user_data, "_keeps_profile", False):
        return

    def clear_user_data(self) -> None:
        if not edge._state["private_mode"]:
            return
        try:
            process = edge.Process.GetProcessById(edge.Convert.ToInt32(self.webview.CoreWebView2.BrowserProcessId))
            self.webview.Dispose()
            process.WaitForExit(3000)
        except Exception as exc:  # noqa: BLE001  (WebView2 already gone)
            edge.logger.warning(f"Failed to close WebView2: {exc}")

    clear_user_data._keeps_profile = True
    edge.EdgeChrome.clear_user_data = clear_user_data


def drop_webview2_environment(environ: dict | None = None) -> list[str]:
    """Remove the WEBVIEW2_* variables before WebView2 starts.

    WebView2 reads them (browser folder, extra browser arguments, data folder,
    channel) and any program can set them in HKCU\\Environment, which an elevated
    Dashboard inherits. Returns the names removed, never their values.
    """
    env = os.environ if environ is None else environ
    names = [k for k in list(env) if k.upper().startswith("WEBVIEW2_")]
    for k in names:
        del env[k]
    return names


def read_version() -> str:
    return release_notice.read_local_version(app_dir())


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _elevated_command() -> tuple[str, str]:
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    exe = Path(sys.executable)
    windowed = exe.with_name("pythonw.exe")
    return str(windowed if windowed.is_file() else exe), f'"{Path(__file__).resolve()}"'


def relaunch_elevated() -> bool:
    """Start an elevated copy (UAC). True if it started; False if refused, so we keep running unelevated."""
    exe, params = _elevated_command()
    shell32 = ctypes.windll.shell32
    shell32.ShellExecuteW.restype = ctypes.c_void_p
    rc = shell32.ShellExecuteW(None, "runas", exe, params, str(app_dir()), 1)
    code = 0 if rc is None else int(rc)
    return guard.elevation_accepted(code)


# The only Api methods the page can call (window_chrome.PageApi refuses every other name).
PAGE_API = WINDOW_API + (
    "blackbox_status",
    "check_latest_release",
    "clear_blacklist",
    "close_connection",
    "conn_stats",
    "conn_watch",
    "copy_about_path",
    "copy_crypto_address",
    "copy_repo_url",
    "disk_io",
    "export_diagnostic",
    "get_about_local_paths",
    "get_legal_document",
    "get_update_check_pref",
    "get_version",
    "import_blacklist",
    "kill_process",
    "list_crypto_donations",
    "list_drives",
    "net_stats",
    "open_blackbox",
    "open_drive",
    "open_release_page",
    "open_support_url",
    "set_suite_language",
    "set_update_check_pref",
    "sys_stats",
    "system_info",
)


class Api(WindowChromeMixin):
    def __init__(self) -> None:
        self._io = disk_sensors.IoSampler()
        self._net = net.NetSampler()
        self._cpu = cpu.CpuSampler()
        self._mem = memory.MemSampler()
        self._procs = procs.ProcessSampler()
        self._gpu = gpu.GpuSampler()
        self._hw = lhm.HardwareMonitor(lhm_dir(), lhm_hash_file())
        self._conn: connmon.ConnectionMonitor | None = None
        self._conn_lock = threading.Lock()

    def _monitor(self) -> connmon.ConnectionMonitor:
        # pywebview runs each bridge call on its own thread. conn_watch and conn_stats
        # arrive together when the tab opens: build the monitor once.
        with self._conn_lock:
            if self._conn is None:
                self._conn = connmon.ConnectionMonitor(data_dir() / "geo", blacklist_path())
            return self._conn

    def list_drives(self) -> dict:
        try:
            items = drives.list_drives()
            for d in items:
                info = disk_sensors.device_info(d["letter"], d["serial"]) if d["kind"] in _TEMP_KINDS else {}
                d["bus"] = info.get("bus", "")
                d["model"] = info.get("model", "")
                d["media"] = info.get("media", "")
                d["rpm"] = info.get("rpm")
                d["temp"] = disk_sensors.temperature(info.get("disk"))
                d["health"] = disk_sensors.health(info.get("disk"), info.get("bus", ""), info.get("model", ""), info.get("media", ""))
            return {"ok": True, "drives": items, "admin": is_admin()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "drives": [], "admin": is_admin()}

    def disk_io(self) -> dict:
        try:
            return {"ok": True, "io": self._io.sample()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "io": {}}

    def net_stats(self, include_virtual: bool = False) -> dict:
        try:
            virtual = guard.as_bool(include_virtual)
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "adapters": []}
        try:
            return {"ok": True, "adapters": self._net.sample(virtual)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "adapters": []}

    def system_info(self) -> dict:
        try:
            return {"ok": True, **sysinfo.static_info()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def sys_stats(self, view: str = "") -> dict:
        """One poll for every hardware tab; `view` adds the heavy per-process tables of the visible tab."""
        try:
            view = guard.as_view(view)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            hw = self._hw
            # pywebview imports pythonnet while the GUI starts; loading it concurrently from the sensor thread breaks `clr`.
            hw.start()
            plist = self._procs.sample()
            gpu_list = hw.gpus()
            res = {
                "ok": True,
                "cpu": self._cpu.sample(),
                "mem": self._mem.sample(plist),
                "gpu": self._gpu.sample(view == "gpu", {p["pid"]: p["name"] for p in plist}, gpu_list),
                "battery": battery.sample(),
                "sensors": {
                    **hw.status(),
                    "cpu": hw.cpu(),
                    "memory": hw.memory(),
                    "gpu": lhm.legacy_gpu(gpu_list),
                    "fans": hw.fans(),
                    "temps": hw.temperatures(),
                    "voltages": hw.voltages(),
                },
                "admin": is_admin(),
            }
            keep = ("pid", "name", "cpu", "private_ws", "working_set", "threads", "handles")
            if view == "cpu":
                res["top_cpu"] = [
                    {**{k: p[k] for k in keep}, "protected": procs.is_protected(p["pid"], p["name"], p["ppid"])}
                    for p in procs.top(plist, "cpu", 12)
                ]
            elif view == "memory":
                res["top_mem"] = [{k: p[k] for k in keep} for p in procs.top(plist, "private_ws", 12)]
            return res
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def kill_process(self, pid: int, name: str) -> dict:
        try:
            pid_i = guard.as_pid(pid)
            proc_name = guard.as_process_name(name)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            return procs.terminate(pid_i, proc_name)
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def conn_stats(self, resolve: bool = True) -> dict:
        try:
            do_resolve = guard.as_bool(resolve)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            res = self._monitor().stats(do_resolve)
            res["admin"] = is_admin()
            return res
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def conn_watch(self, on: bool = False) -> dict:
        """Arm or stop Npcap. The Connections tab calls this; boot does not."""
        try:
            enabled = guard.as_bool(on)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        with self._conn_lock:
            idle = self._conn is None
        if not enabled and idle:
            return {"ok": True, "capture": False}
        self._monitor().set_capture(enabled)
        return {"ok": True, "capture": enabled}

    def close_connection(self, local_port: int, remote: str, remote_port: int) -> dict:
        try:
            local = guard.as_port(local_port)
            address = guard.as_ipv4(remote)
            remote_p = guard.as_port(remote_port)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            return self._monitor().close(local, address, remote_p)
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def import_blacklist(self) -> dict:
        # pywebview only takes letters, digits and spaces before the parenthesis (test_page_api).
        picked = self._window.create_file_dialog(
            webview.OPEN_DIALOG,
            file_types=("IP list (*.txt;*.list;*.csv)", "All files (*.*)")
            if release_notice.suite_language() == "en"
            else ("Liste IP (*.txt;*.list;*.csv)", "Tous les fichiers (*.*)"),
        ) if self._window else None
        if not picked:
            return {"ok": False, "cancelled": True}
        try:
            path = guard.as_blacklist_import(picked)
            count = self._monitor().blacklist.import_file(path)
            return {"ok": True, "count": count}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def clear_blacklist(self, confirm: bool = False) -> dict:
        try:
            if not guard.as_bool(confirm):
                return {"ok": False, "error": "Confirmation requise."}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        self._monitor().blacklist.clear()
        return {"ok": True, "count": 0}

    def open_drive(self, letter: str = "") -> dict:
        try:
            key = guard.as_drive_letter(letter)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        root = f"{key}:\\"
        if not any(d["letter"] == key for d in drives.list_drives()):
            return {"ok": False, "error": "drive not mounted"}
        try:
            os.startfile(root)  # type: ignore[attr-defined]
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def blackbox_status(self) -> dict:
        try:
            return {"ok": True, **blackbox.status(int(time.time() * 1000))}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def open_blackbox(self) -> dict:
        try:
            blackbox.open_app()
            return {"ok": True}
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def _diagnostic_report(self) -> dict:
        hw = self._hw
        hw.start()
        deadline = time.monotonic() + _LHM_WAIT_S
        while hw.status()["status"] == "loading" or (hw.status()["status"] == "ready" and not hw.sensors()):
            if time.monotonic() >= deadline:
                break
            time.sleep(0.25)
        gpu_list = hw.gpus()
        published = self._gpu.sample(False, {}, gpu_list)["gpus"]
        return diagnostic.build(
            version=read_version(),
            admin=is_admin(),
            standard=not is_admin(),
            lhm_status=hw.status(),
            lhm_hardware=hw.hardware(),
            sensors=hw.sensors(),
            gpu_diag=self._gpu.diag(),
            published_gpus=published,
            fans=hw.fans(),
            battery=battery.sample(),
            hidden=diagnostic.secrets(),
        )

    def export_diagnostic(self) -> dict:
        """Ask where to save, then write the hardware diagnostic the user can send."""
        if not self._window:
            return {"ok": False, "error": "fenêtre absente"}
        picked = self._window.create_file_dialog(
            webview.SAVE_DIALOG,
            save_filename=diagnostic.default_name(),
            file_types=("Diagnostic JSON (*.json)",),
        )
        if not picked:
            return {"ok": False, "cancelled": True}
        try:
            path = diagnostic.as_save_path(picked)
            report = self._diagnostic_report()
            size = diagnostic.write(path, report)
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        try:
            shell_open.reveal_file(path)
        except (OSError, ValueError):
            pass
        return {
            "ok": True,
            "path": str(path),
            "bytes": size,
            "sensors": report["lhm"]["sensor_count"],
            "gpus": len(report["published"]["gpus"]),
            "fans": len(report["published"]["fans"]),
        }

    def get_version(self) -> dict:
        return {"ok": True, "version": read_version(), "test": test_build.is_test_build()}

    def get_update_check_pref(self) -> dict:
        return {
            "ok": True,
            "checkGithubUpdates": release_notice.is_github_update_check_enabled(),
            "path": str(release_notice.settings_write_path()),
            "repoUrl": release_notice.REPO_URL,
            "language": release_notice.suite_language(),
        }

    def set_update_check_pref(self, enabled: bool = True) -> dict:
        try:
            flag = guard.as_bool(enabled)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return release_notice.set_github_update_check(flag)

    def set_suite_language(self, language: str = "fr") -> dict:
        if not isinstance(language, str):
            return {"ok": False, "error": "language must be fr or en"}
        return release_notice.set_suite_language(language)

    def check_latest_release(self) -> dict:
        return release_notice.check_latest(app_dir())

    def open_release_page(self, url: str = "") -> dict:
        if not isinstance(url, str):
            return {"ok": False, "error": "release URL rejected"}
        return release_notice.open_release_url(url)

    def get_about_local_paths(self) -> dict:
        return about_info.about_local_paths(app_dir())

    def get_legal_document(self, name: str = "", lang: str = "") -> dict:
        if not isinstance(name, str) or not isinstance(lang, str):
            return {"ok": False, "error": "document inconnu"}
        language = lang or release_notice.suite_language()
        return about_info.read_legal(ui_dir(), name, language)

    def open_support_url(self, kind: str = "") -> dict:
        if not isinstance(kind, str):
            return {"ok": False, "error": "unknown support kind"}
        return about_info.open_support_url(kind)

    def list_crypto_donations(self) -> dict:
        return about_info.list_crypto_donations()

    def copy_crypto_address(self, asset_id: str = "") -> dict:
        if not isinstance(asset_id, str):
            return {"ok": False, "error": "unknown asset"}
        return about_info.copy_crypto_address(asset_id)

    def copy_repo_url(self) -> dict:
        return about_info.copy_repo_url()

    def copy_about_path(self, path_id: str = "") -> dict:
        if not isinstance(path_id, str):
            return {"ok": False, "error": "unknown path"}
        return about_info.copy_about_path(path_id)


def main() -> None:
    # Default launch still asks for admin. --standard / DASHBOARD_STANDARD skips that
    # relaunch so the same program can run with the features that need elevation hidden.
    standard = guard.standard_requested(sys.argv[1:], os.environ.get("DASHBOARD_STANDARD"))
    if not is_admin() and not standard and relaunch_elevated():
        return
    drop_webview2_environment()
    prepare_admin_data()
    apply_webview_settings(getattr(webview, "settings", None))
    index = ui_dir() / "index.html"
    if not index.is_file():
        raise SystemExit(f"UI missing: {index}")
    window = create_tool_window(
        title=test_build.label("Dashboard — Mr-Aurevo-X"),
        url=index.as_uri(),
        js_api=Api(),
        page_api=PAGE_API,
        width=1080,
        height=720,
        min_size=MIN_SIZE,
        background_color="#030304",
    )
    install_ui_guard(window, ui_dir())
    storage = str(webview_storage_dir())
    if is_admin():
        keep_webview_profile_on_close()
    webview.start(private_mode=True, storage_path=storage)


if __name__ == "__main__":
    main()
