"""Thin ctypes wrappers around the Windows bits PicKit needs."""
from __future__ import annotations

import ctypes
import json
import os
import socket
import struct
import sys
import threading
import time
import winreg
from ctypes import wintypes as wt
from dataclasses import dataclass
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

CF_TEXT = 1
CF_UNICODETEXT = 13
CF_HDROP = 15
GMEM_MOVEABLE = 0x0002

WM_HOTKEY = 0x0312
WM_APPLY_HOTKEY = 0x0400 + 1
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

VK_CONTROL = 0x11
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002

user32.OpenClipboard.argtypes = [wt.HWND]
user32.OpenClipboard.restype = wt.BOOL
user32.EmptyClipboard.restype = wt.BOOL
user32.CloseClipboard.restype = wt.BOOL
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.SetClipboardData.restype = wt.HANDLE
user32.EnumClipboardFormats.argtypes = [wt.UINT]
user32.EnumClipboardFormats.restype = wt.UINT
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_void_p]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL

kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HGLOBAL
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalUnlock.restype = wt.BOOL
kernel32.GetCurrentThreadId.restype = wt.DWORD
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

shell32.DragQueryFileW.argtypes = [wt.HANDLE, wt.UINT, wt.LPWSTR, wt.UINT]
shell32.DragQueryFileW.restype = wt.UINT


class MSG(ctypes.Structure):
    _fields_ = [
        ("hWnd", wt.HWND),
        ("message", wt.UINT),
        ("wParam", wt.WPARAM),
        ("lParam", wt.LPARAM),
        ("time", wt.DWORD),
        ("pt", wt.POINT),
    ]


# --------------------------------------------------------------------- DPI
def enable_dpi_awareness() -> None:
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness(1)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def window_root(hwnd: int) -> int:
    return int(user32.GetAncestor(wt.HWND(hwnd), 2)) if hwnd else 0


def force_foreground(hwnd: int) -> bool:
    """Bring a window to the foreground even when another process owns the focus."""
    if not hwnd:
        return False
    fg = int(user32.GetForegroundWindow())
    if fg == hwnd:
        return True
    thread_fg = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    thread_me = int(kernel32.GetCurrentThreadId())
    attached = False
    try:
        if thread_fg and thread_fg != thread_me:
            attached = bool(user32.AttachThreadInput(thread_fg, thread_me, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(thread_fg, thread_me, False)
    return int(user32.GetForegroundWindow()) == hwnd


def is_foreground_window(hwnd: int) -> bool:
    fg = int(user32.GetForegroundWindow())
    if not fg or not hwnd:
        return False
    return window_root(fg) == window_root(hwnd)


def foreground_pid() -> int:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


# ---------------------------------------------------------------- clipboard
def _alloc_global(data: bytes):
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        return None
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        return None
    try:
        ctypes.memmove(pointer, data, len(data))
    finally:
        kernel32.GlobalUnlock(handle)
    return handle


def _open_clipboard(retries: int = 8) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def read_clipboard_files() -> list[str]:
    if not _open_clipboard():
        return []
    try:
        handle = user32.GetClipboardData(CF_HDROP)
        if not handle:
            return []
        count = shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)
        buffer = ctypes.create_unicode_buffer(32768)
        files: list[str] = []
        for index in range(count):
            if shell32.DragQueryFileW(handle, index, buffer, 32768):
                files.append(buffer.value)
        return files
    finally:
        user32.CloseClipboard()


def read_clipboard_text() -> str | None:
    if not _open_clipboard():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def clipboard_has_other_formats() -> bool:
    if not _open_clipboard():
        return False
    try:
        fmt = 0
        while True:
            fmt = user32.EnumClipboardFormats(fmt)
            if not fmt:
                break
            if fmt not in (CF_TEXT, CF_UNICODETEXT, CF_HDROP, 7, 16, 17):
                return True
        return False
    finally:
        user32.CloseClipboard()


def _write_clipboard(files: list[str] | None, text: str | None) -> None:
    if not _open_clipboard():
        return
    try:
        user32.EmptyClipboard()
        if files:
            payload = ("".join(p + "\x00" for p in files) + "\x00").encode("utf-16-le")
            header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
            handle = _alloc_global(header + payload)
            if handle:
                user32.SetClipboardData(CF_HDROP, handle)
        elif text:
            data = (text + "\x00").encode("utf-16-le")
            handle = _alloc_global(data)
            if handle:
                user32.SetClipboardData(CF_UNICODETEXT, handle)
    finally:
        user32.CloseClipboard()


@dataclass
class ClipSnapshot:
    seq: int
    files: list[str]
    text: str | None
    other: bool


def snapshot_clipboard() -> ClipSnapshot:
    return ClipSnapshot(
        seq=int(user32.GetClipboardSequenceNumber()),
        files=read_clipboard_files(),
        text=read_clipboard_text(),
        other=clipboard_has_other_formats(),
    )


def restore_clipboard(snapshot: ClipSnapshot) -> None:
    if snapshot.files:
        _write_clipboard(snapshot.files, None)
    elif snapshot.text:
        _write_clipboard(None, snapshot.text)
    elif not snapshot.other:
        if _open_clipboard():
            try:
                user32.EmptyClipboard()
            finally:
                user32.CloseClipboard()


VK_SHIFT = 0x10
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C

user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def modifiers_down() -> list[int]:
    """Physical modifier keys currently held (Ctrl/Alt/Shift/Win)."""
    held = []
    for vk in (VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN):
        if user32.GetAsyncKeyState(vk) & 0x8000:
            held.append(vk)
    return held


def wait_modifiers_up(timeout: float = 0.45) -> bool:
    """Wait for the user to let go of the hotkey before injecting Ctrl+C.

    Pressing Ctrl+Alt+I and injecting Ctrl+C while Alt is still physically down
    makes Explorer see Ctrl+Alt+C, so the copy never happens.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not modifiers_down():
            return True
        time.sleep(0.012)
    return False


def force_release_modifiers() -> None:
    for vk in (VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, None)


def send_copy_shortcut() -> None:
    user32.keybd_event(VK_CONTROL, 0, 0, None)
    user32.keybd_event(VK_C, 0, 0, None)
    time.sleep(0.02)
    user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, None)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, None)


# ------------------------------------------------------------------ hotkeys
_SPECIAL = {
    "space": 0x20, "tab": 0x09, "enter": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "plus": 0xBB, "minus": 0xBD,
    ",": 0xBC, ".": 0xBE, "/": 0xBF, ";": 0xBA, "'": 0xDE,
    "[": 0xDB, "]": 0xDD, "\\": 0xDC, "`": 0xC0,
}

_VK_LABEL = {v: k for k, v in _SPECIAL.items()}
_MOD_LABEL = [(MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"), (MOD_WIN, "Win")]


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    mods = 0
    key = None
    for raw in (spec or "").lower().replace(" ", "").split("+"):
        if not raw:
            continue
        if raw in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif raw == "alt":
            mods |= MOD_ALT
        elif raw == "shift":
            mods |= MOD_SHIFT
        elif raw in ("win", "super", "meta"):
            mods |= MOD_WIN
        elif raw in _SPECIAL:
            key = _SPECIAL[raw]
        elif raw.startswith("f") and raw[1:].isdigit() and 1 <= int(raw[1:]) <= 24:
            key = 0x70 + int(raw[1:]) - 1
        elif len(raw) == 1 and raw.isalnum():
            key = ord(raw.upper())
    if key is None or mods == 0:
        return None
    return mods, key


def format_hotkey(spec: str) -> str:
    combo = parse_hotkey(spec)
    if not combo:
        return spec or ""
    mods, vk = combo
    parts = [label for bit, label in _MOD_LABEL if mods & bit]
    name = _VK_LABEL.get(vk)
    if name is None:
        if 0x70 <= vk <= 0x87:
            name = f"F{vk - 0x70 + 1}"
        else:
            name = chr(vk)
        name = name.upper()
    return "+".join(parts + [name])


class HotkeyThread(threading.Thread):
    """Owns a thread with a message loop so RegisterHotKey can post WM_HOTKEY."""

    def __init__(self, spec: str, on_hotkey):
        super().__init__(daemon=True, name="pickit-hotkey")
        self.spec = spec
        self.on_hotkey = on_hotkey
        self.thread_id = 0
        self.ready = threading.Event()
        self.applied = threading.Event()
        self.ok = False
        self.error = ""
        self._lock = threading.Lock()
        self._want: tuple[int, int] | None = None
        self._current: tuple[int, int] | None = None

    def run(self) -> None:
        self.thread_id = int(kernel32.GetCurrentThreadId())
        self._apply(parse_hotkey(self.spec))
        self.ready.set()
        msg = MSG()
        while True:
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result in (0, -1):
                break
            if msg.message == WM_HOTKEY:
                try:
                    self.on_hotkey()
                except Exception:
                    pass
            elif msg.message == WM_APPLY_HOTKEY:
                with self._lock:
                    want = self._want
                self._apply(want)

    def _apply(self, combo: tuple[int, int] | None) -> None:
        if self._current is not None:
            user32.UnregisterHotKey(None, 1)
            self._current = None
        self.ok = False
        self.error = ""
        if combo is None:
            self.error = "快捷键格式不正确"
        elif user32.RegisterHotKey(None, 1, combo[0] | MOD_NOREPEAT, combo[1]):
            self._current = combo
            self.ok = True
        else:
            self.error = "快捷键已被其他程序占用"
        self.applied.set()

    def change(self, spec: str) -> tuple[bool, str]:
        combo = parse_hotkey(spec)
        self.applied.clear()
        with self._lock:
            self._want = combo
        user32.PostThreadMessageW(self.thread_id, WM_APPLY_HOTKEY, 0, 0)
        self.applied.wait(1.0)
        if self.ok:
            self.spec = spec
            return True, ""
        return False, self.error or "无法注册快捷键"

    def stop(self) -> None:
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)  # WM_QUIT


# ---------------------------------------------------------------- autostart
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    launcher = Path(__file__).resolve().parent.parent / "PicKit.pyw"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{exe}" "{launcher}" --minimized'


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, "PicKit", 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, "PicKit")
            except FileNotFoundError:
                pass


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            winreg.QueryValueEx(key, "PicKit")
            return True
    except OSError:
        return False


# ------------------------------------------------------------------ recycle
class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND),
        ("wFunc", wt.UINT),
        ("pFrom", ctypes.c_wchar_p),
        ("pTo", ctypes.c_wchar_p),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wt.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", ctypes.c_wchar_p),
    ]


FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400


def recycle_files(paths: list[str]) -> bool:
    if not paths:
        return False
    joined = "\x00".join(str(Path(p)) for p in paths) + "\x00\x00"
    op = SHFILEOPSTRUCTW(None, FO_DELETE, joined, None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI,
                         False, None, None)
    result = shell32.SHFileOperationW(ctypes.byref(op))
    return result == 0 and not op.fAnyOperationsAborted


# --------------------------------------------------------- single instance
class SingleInstance:
    """Named mutex + localhost socket so a second launch hands files to the first."""

    def __init__(self, name: str = "PicKit"):
        self.mutex = kernel32.CreateMutexW(None, False, f"Local\\{name}-single-instance")
        self.primary = ctypes.get_last_error() != 183
        from .settings import appdata_dir

        self.port_file = appdata_dir() / "instance.json"
        self.server: socket.socket | None = None

    def start_server(self, on_message) -> None:
        if not self.primary:
            return
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind(("127.0.0.1", 0))
            server.listen(4)
        except OSError:
            return
        self.server = server
        port = server.getsockname()[1]
        try:
            self.port_file.write_text(json.dumps({"pid": os.getpid(), "port": port}),
                                      encoding="utf-8")
        except OSError:
            pass

        def loop() -> None:
            while True:
                try:
                    conn, _addr = server.accept()
                except OSError:
                    return
                with conn:
                    try:
                        conn.settimeout(2.0)
                        raw = conn.recv(4 << 20)
                        if raw:
                            on_message(json.loads(raw.decode("utf-8")))
                    except Exception:
                        pass

        threading.Thread(target=loop, daemon=True, name="pickit-ipc").start()

    def notify_existing(self, payload: dict, timeout: float = 1.5) -> bool:
        try:
            info = json.loads(self.port_file.read_text(encoding="utf-8"))
            port = int(info["port"])
        except Exception:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=timeout) as conn:
                conn.sendall(json.dumps(payload).encode("utf-8"))
            return True
        except OSError:
            return False

    def cleanup(self) -> None:
        try:
            if self.server:
                self.server.close()
        except OSError:
            pass
