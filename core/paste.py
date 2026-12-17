"""Paste a transcript into the window where dictation started.

Windows only. Vocis's own windows are never the target. Ctrl+V is sent
after that window is focused; if Windows will not give up the foreground,
WM_PASTE goes to the same window's text control.
"""

from __future__ import annotations

import sys
import time

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32

    _ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = (
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        )

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = (
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        )

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = (
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        )

    class _INPUTUNION(ctypes.Union):
        _fields_ = (
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
            ("hi", _HARDWAREINPUT),
        )

    class _INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = (
            ("type", wintypes.DWORD),
            ("u", _INPUTUNION),
        )

    _INPUT_KEYBOARD = 1
    _KEYEVENTF_KEYUP = 0x0002
    _VK_CONTROL = 0x11
    _VK_MENU = 0x12
    _VK_V = 0x56
    _SW_RESTORE = 9
    _CF_UNICODETEXT = 13
    _GMEM_MOVEABLE = 0x0002

    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    _user32.AttachThreadInput.restype = wintypes.BOOL
    _user32.BringWindowToTop.argtypes = [wintypes.HWND]
    _user32.BringWindowToTop.restype = wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    _user32.OpenClipboard.restype = wintypes.BOOL
    _user32.EmptyClipboard.restype = wintypes.BOOL
    _user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    _user32.SetClipboardData.restype = wintypes.HANDLE
    _user32.CloseClipboard.restype = wintypes.BOOL
    _user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, _ULONG_PTR]
    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _user32.SendInput.restype = wintypes.UINT
    _user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    _user32.MapVirtualKeyW.restype = wintypes.UINT
    _user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.c_void_p]
    _user32.GetGUIThreadInfo.restype = wintypes.BOOL
    _user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
    ]
    _user32.SendMessageTimeoutW.restype = wintypes.LPARAM

    class _GUITHREADINFO(ctypes.Structure):
        _fields_ = (
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("hwndActive", wintypes.HWND),
            ("hwndFocus", wintypes.HWND),
            ("hwndCapture", wintypes.HWND),
            ("hwndMenuOwner", wintypes.HWND),
            ("hwndMoveSize", wintypes.HWND),
            ("hwndCaret", wintypes.HWND),
            ("rcCaret", wintypes.RECT),
        )

    _KEYEVENTF_SCANCODE = 0x0008
    _WM_PASTE = 0x0302
    _SMTO_ABORTIFHUNG = 0x0002
    _MAPVK_VK_TO_VSC = 0

    _kernel32.GetCurrentProcessId.restype = wintypes.DWORD
    _kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    _kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    _kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL
    _kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalFree.restype = wintypes.HGLOBAL


def _addr(hwnd: object) -> int:
    """HWND, None, or int → integer. int(ctypes.HWND) is not reliable."""
    if hwnd is None or isinstance(hwnd, bool):
        return 0
    if isinstance(hwnd, int):
        return hwnd
    value = getattr(hwnd, "value", None)
    if value is None:
        return 0
    return int(value)


def current_foreground_hwnd() -> int:
    """Top-level window under the hotkey. 0 when this is not Windows."""
    if sys.platform != "win32":
        return 0
    return _addr(_user32.GetForegroundWindow())


def is_our_window(hwnd: int) -> bool:
    """True when the window belongs to this process (Vocis itself)."""
    if sys.platform != "win32" or not hwnd:
        return False
    return _window_pid(wintypes.HWND(int(hwnd))) == int(_kernel32.GetCurrentProcessId())


def choose_paste_target(hinted: int, remembered: int) -> int:
    """Prefer the window under the hotkey, then the last foreign window.

    Vocis's own windows are never a paste target: the transcript field
    already shows the text, and Ctrl+V there would duplicate it.
    """
    for hwnd in (int(hinted or 0), int(remembered or 0)):
        if hwnd and not is_our_window(hwnd):
            return hwnd
    return 0


def paste_into(hwnd: int, text: str) -> bool:
    """Put `text` on the clipboard and insert it into `hwnd`.

    First try is Ctrl+V after focusing that window — the same key the user
    would press. If Windows will not give up the foreground, WM_PASTE goes
    to the window's focused control instead, so the text still lands in the
    editor that was open during recording.
    """
    if sys.platform != "win32" or not hwnd or not text:
        return False
    handle = wintypes.HWND(int(hwnd))
    if not _user32.IsWindow(handle):
        return False
    if is_our_window(int(hwnd)):
        return False
    if not _set_clipboard_text(text):
        return False
    if _force_foreground(handle):
        time.sleep(0.05)
        if _addr(_user32.GetForegroundWindow()) == int(hwnd) and _send_ctrl_v():
            return True
    return _wm_paste(handle)


def _window_thread_and_pid(hwnd: wintypes.HWND) -> tuple[int, int]:
    pid = wintypes.DWORD()
    thread = int(_user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)))
    return thread, int(pid.value)


def _window_pid(hwnd: wintypes.HWND) -> int:
    return _window_thread_and_pid(hwnd)[1]


def _force_foreground(hwnd: wintypes.HWND) -> bool:
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, _SW_RESTORE)
    if _addr(_user32.GetForegroundWindow()) == _addr(hwnd):
        return True

    current = int(_kernel32.GetCurrentThreadId())
    target_thread, _pid = _window_thread_and_pid(hwnd)
    foreground = _user32.GetForegroundWindow()
    foreground_thread = _window_thread_and_pid(foreground)[0] if _addr(foreground) else 0

    attached: list[int] = []
    for thread in (foreground_thread, target_thread):
        if thread and thread != current and thread not in attached:
            if _user32.AttachThreadInput(current, thread, True):
                attached.append(thread)

    _user32.BringWindowToTop(hwnd)
    _user32.SetForegroundWindow(hwnd)
    if _addr(_user32.GetForegroundWindow()) != _addr(hwnd):
        # Windows blocks SetForegroundWindow unless this process just
        # produced input. A bare Alt tap is the usual way through.
        _user32.keybd_event(_VK_MENU, 0, 0, 0)
        _user32.keybd_event(_VK_MENU, 0, _KEYEVENTF_KEYUP, 0)
        _user32.SetForegroundWindow(hwnd)

    for thread in attached:
        _user32.AttachThreadInput(current, thread, False)

    return _addr(_user32.GetForegroundWindow()) == _addr(hwnd)


def _set_clipboard_text(text: str) -> bool:
    data = (text or "").encode("utf-16-le") + b"\x00\x00"
    for _ in range(25):
        if _user32.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return False

    allocated = None
    try:
        if not _user32.EmptyClipboard():
            return False
        allocated = _kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(data))
        if not allocated:
            return False
        locked = _kernel32.GlobalLock(allocated)
        if not locked:
            return False
        ctypes.memmove(locked, data, len(data))
        _kernel32.GlobalUnlock(allocated)
        # Clipboard owns the block after a successful SetClipboardData.
        if not _user32.SetClipboardData(_CF_UNICODETEXT, allocated):
            return False
        allocated = None
        return True
    finally:
        _user32.CloseClipboard()
        if allocated:
            _kernel32.GlobalFree(allocated)


def _send_ctrl_v() -> bool:
    # Scan codes, not virtual keys alone: some editors ignore a bare VK chord.
    ctrl = int(_user32.MapVirtualKeyW(_VK_CONTROL, _MAPVK_VK_TO_VSC) or 0x1D)
    vee = int(_user32.MapVirtualKeyW(_VK_V, _MAPVK_VK_TO_VSC) or 0x2F)
    inputs = (_INPUT * 4)()
    sequence = (
        (_VK_CONTROL, ctrl, _KEYEVENTF_SCANCODE),
        (_VK_V, vee, _KEYEVENTF_SCANCODE),
        (_VK_V, vee, _KEYEVENTF_SCANCODE | _KEYEVENTF_KEYUP),
        (_VK_CONTROL, ctrl, _KEYEVENTF_SCANCODE | _KEYEVENTF_KEYUP),
    )
    for index, (vk, scan, flags) in enumerate(sequence):
        inputs[index].type = _INPUT_KEYBOARD
        inputs[index].ki.wVk = vk
        inputs[index].ki.wScan = scan
        inputs[index].ki.dwFlags = flags
    sent = _user32.SendInput(
        4,
        ctypes.cast(inputs, ctypes.POINTER(_INPUT)),
        ctypes.sizeof(_INPUT),
    )
    return int(sent) == 4


def _wm_paste(top_level: wintypes.HWND) -> bool:
    """Insert clipboard text into the target thread's focused control."""
    thread, _pid = _window_thread_and_pid(top_level)
    info = _GUITHREADINFO()
    info.cbSize = ctypes.sizeof(_GUITHREADINFO)
    focus = top_level
    if thread and _user32.GetGUIThreadInfo(thread, ctypes.byref(info)):
        focused = _addr(info.hwndFocus)
        if focused and _user32.IsWindow(wintypes.HWND(focused)):
            focus = wintypes.HWND(focused)
    result = wintypes.DWORD()
    sent = _user32.SendMessageTimeoutW(
        focus,
        _WM_PASTE,
        0,
        0,
        _SMTO_ABORTIFHUNG,
        300,
        ctypes.byref(result),
    )
    return bool(sent)
