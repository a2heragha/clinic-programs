# -*- coding: utf-8 -*-
"""Windows only: the few things the program asks of Windows itself, asked directly (ctypes).
They used to go through hidden PowerShell commands, which antiviruses rightly distrust — a clinic's computer refused the download."""
import ctypes, os
from ctypes import wintypes

_HR = ctypes.HRESULT


class GUID(ctypes.Structure):
    _fields_ = [('a', wintypes.DWORD), ('b', wintypes.WORD), ('c', wintypes.WORD), ('d', ctypes.c_ubyte * 8)]

    def __init__(self, a, b=0, c=0, d=(0xC0, 0, 0, 0, 0, 0, 0, 0x46)):
        super().__init__(a, b, c, (ctypes.c_ubyte * 8)(*d))


def _call(obj, n, *args):
    """the n-th function of a COM object; args: (type, value). A failure raises OSError"""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    f = ctypes.WINFUNCTYPE(_HR, ctypes.c_void_p, *[t for t, _ in args])(table[n])
    return f(obj, *[v for _, v in args])


def desktop():
    buf = ctypes.create_unicode_buffer(1024)
    ctypes.oledll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)          # CSIDL_DESKTOPDIRECTORY (OneDrive's too)
    return buf.value


def shortcut(link, target, folder, icon=''):
    """link: the full name of the .lnk file"""
    ole, text = ctypes.oledll.ole32, wintypes.LPCWSTR
    done = ctypes.windll.ole32.CoInitialize(None) in (0, 1)
    link_, file_ = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole.CoCreateInstance(ctypes.byref(GUID(0x21401)), None, 1, ctypes.byref(GUID(0x214F9)), ctypes.byref(link_))           # ShellLink, IShellLinkW
        _call(link_, 20, (text, target))                                       # SetPath
        _call(link_, 9, (text, folder))                                        # SetWorkingDirectory
        if icon:
            _call(link_, 17, (text, icon), (ctypes.c_int, 0))                  # SetIconLocation
        _call(link_, 0, (ctypes.POINTER(GUID), ctypes.byref(GUID(0x10B))), (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(file_)))       # IPersistFile
        _call(file_, 6, (text, link), (wintypes.BOOL, True))                   # Save
    finally:
        for o in (file_, link_):
            if o:
                table = ctypes.cast(o, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(o)                 # Release
        if done:
            ctypes.windll.ole32.CoUninitialize()


def _k32():
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    return k


def processes(names, part):
    """the running programs called one of names (chrome.exe …) whose command line contains part"""
    k, nt, out = _k32(), ctypes.WinDLL('ntdll'), []
    nt.NtQueryInformationProcess.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG))
    ids, got = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    k.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(got))
    for pid in ids[:got.value // 4]:
        h = k.OpenProcess(0x1000, False, pid) if pid else None                 # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) or os.path.basename(buf.value).lower() not in names:
                continue
            size = wintypes.ULONG()
            nt.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(size))   # the command line (Windows 8.1 and later)
            if not size.value or size.value > 1 << 20:
                continue
            raw = ctypes.create_string_buffer(size.value)
            if nt.NtQueryInformationProcess(h, 60, raw, size.value, ctypes.byref(size)) != 0:
                continue
            length = int.from_bytes(raw.raw[:2], 'little')                     # a UNICODE_STRING: its length, then where it is
            at = ctypes.c_void_p.from_buffer(raw, 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 4).value
            if at and part.lower() in ctypes.wstring_at(at, length // 2).lower():
                out.append(pid)
        finally:
            k.CloseHandle(h)
    return out


def end(pid):
    k = _k32()
    h = k.OpenProcess(0x0001, False, pid)                                      # PROCESS_TERMINATE
    if h:
        k.TerminateProcess(h, 0)
        k.CloseHandle(h)
