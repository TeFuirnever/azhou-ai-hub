"""Keep Windows path components stable while publishing a managed receipt record."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path


class _FileTime(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]


class _FileInformation(ctypes.Structure):
    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("creation", _FileTime), ("access", _FileTime), ("write", _FileTime),
        ("volume", wintypes.DWORD), ("size_high", wintypes.DWORD), ("size_low", wintypes.DWORD),
        ("links", wintypes.DWORD), ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD),
    ]


class _FileBasicInfo(ctypes.Structure):
    _fields_ = [
        ("creation", wintypes.LARGE_INTEGER), ("access", wintypes.LARGE_INTEGER),
        ("write", wintypes.LARGE_INTEGER), ("change", wintypes.LARGE_INTEGER),
        ("attributes", wintypes.DWORD),
    ]


class PathGuard:
    """Pin every path component without granting other handles delete access."""

    def __init__(self) -> None:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._open = kernel.CreateFileW
        self._open.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                               wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self._open.restype = wintypes.HANDLE
        self._info = kernel.GetFileInformationByHandle
        self._info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FileInformation)]
        self._info.restype = wintypes.BOOL
        self._set_info = kernel.SetFileInformationByHandle
        self._set_info.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        self._set_info.restype = wintypes.BOOL
        self._close = kernel.CloseHandle
        self._close.argtypes = [wintypes.HANDLE]
        self._close.restype = wintypes.BOOL
        self._handles: list[int] = []
        self._paths: dict[Path, int] = {}

    def hold(self, path: Path, *, directory: bool, purpose: str = "pin") -> None:
        path = path.absolute()
        for parent in reversed(path.parents):
            if parent not in self._paths:
                self._hold_one(parent, directory=True)
        if path not in self._paths:
            self._hold_one(path, directory=directory, purpose=purpose)

    def private_mode(self, path: Path) -> None:
        """Clear the read-only attribute through the handle already pinned for ``path``."""
        path = path.absolute()
        handle = self._paths[path]
        current = _FileInformation()
        if not self._info(handle, ctypes.byref(current)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not current.attributes & 0x1 or self._clear_read_only(handle, current):
            return
        self._hold_one(path, directory=bool(current.attributes & 0x10), purpose="mutate", replace=handle)
        handle = self._paths[path]
        current = _FileInformation()
        if not self._info(handle, ctypes.byref(current)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not self._clear_read_only(handle, current):
            raise ctypes.WinError(5)

    def _clear_read_only(self, handle: int, current: _FileInformation) -> bool:
        basic = _FileBasicInfo()
        basic.attributes = current.attributes & ~0x1
        if self._set_info(handle, 0, ctypes.byref(basic), ctypes.sizeof(basic)):
            return True
        if ctypes.get_last_error() != 5:
            raise ctypes.WinError(ctypes.get_last_error())
        return False

    def _hold_one(self, path: Path, *, directory: bool, purpose: str = "pin", replace: int | None = None) -> None:
        access = 0x1 | 0x80
        if purpose == "mutate":
            access |= 0x100
        handle = self._open(str(path), access, 0x1 | 0x2, None, 3, 0x02000000 | 0x00200000, None)
        if handle == ctypes.c_void_p(-1).value and purpose == "pin" and directory:
            denied = ctypes.get_last_error()
            if denied == 5:
                access = 0x20 | 0x80
                handle = self._open(str(path), access, 0x1 | 0x2, None, 3, 0x02000000 | 0x00200000, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        self._handles.append(handle)
        info = _FileInformation()
        if not self._info(handle, ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        if info.attributes & 0x400 or bool(info.attributes & 0x10) != directory:
            raise OSError(f"unsafe path component: {path}")
        if replace is not None:
            self._handles.remove(replace)
            self._close(replace)
        self._paths[path] = handle

    def __enter__(self) -> PathGuard:
        return self

    def __exit__(self, *_args: object) -> None:
        for handle in reversed(self._handles):
            self._close(handle)
