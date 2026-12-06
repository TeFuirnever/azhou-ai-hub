"""Probe local NTFS publication primitives using synthetic files."""

import ctypes as C
from ctypes import wintypes as W
from contextlib import ExitStack, contextmanager
from pathlib import Path
import tempfile


HANDLE = C.c_void_p
ULONG = W.DWORD
USHORT = W.WORD
VOID = C.c_void_p
PTR = C.POINTER
PVOID = PTR(VOID)
BOOL = W.BOOL
SYNCHRONIZE = 0x00100000
DELETE = 0x00010000
READ_CONTROL = 0x00020000
FILE_READ_DATA = 0x0001
FILE_WRITE_DATA = 0x0002
FILE_TRAVERSE = 0x0020
FILE_READ_ATTRIBUTES = 0x0080
FILE_ATTRIBUTE_DIRECTORY = 0x0010
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
FILE_OPEN = 1
FILE_CREATE = 2
DIRECTORY_READ = FILE_READ_DATA | FILE_TRAVERSE | FILE_READ_ATTRIBUTES | SYNCHRONIZE
FILE_INFO_RENAME = 10


class UnicodeString(C.Structure):
    _fields_ = [("length", USHORT), ("capacity", USHORT), ("buffer", VOID)]


class ObjectAttributes(C.Structure):
    _fields_ = [
        ("size", ULONG), ("root", HANDLE), ("name", PTR(UnicodeString)),
        ("flags", ULONG), ("security", VOID), ("quality", VOID),
    ]


class IoStatus(C.Structure):
    _fields_ = [("status_or_pointer", VOID), ("information", C.c_size_t)]


class RenameInfo(C.Structure):
    _fields_ = [("replace", W.BOOLEAN), ("root", HANDLE), ("length", ULONG), ("name", W.WCHAR * 1)]


class FileInfo(C.Structure):
    _fields_ = [
        ("attributes", ULONG), ("creation", W.FILETIME), ("access", W.FILETIME), ("write", W.FILETIME),
        ("volume", ULONG), ("size_high", ULONG), ("size_low", ULONG), ("links", ULONG),
        ("index_high", ULONG), ("index_low", ULONG),
    ]


class Acl(C.Structure):
    _fields_ = [
        ("revision", W.BYTE), ("reserved", W.BYTE), ("size", USHORT), ("count", USHORT), ("reserved2", USHORT),
    ]


class AllowAce(C.Structure):
    _fields_ = [
        ("kind", W.BYTE), ("flags", W.BYTE), ("size", USHORT), ("mask", ULONG), ("sid", ULONG),
    ]


def bind(dll, name, arguments, result):
    call = getattr(dll, name)
    call.argtypes = arguments
    call.restype = result
    return call


def check(value):
    if not value:
        raise C.WinError(C.get_last_error())


class NativeFiles:
    def __init__(self):
        kernel = C.WinDLL("kernel32", use_last_error=True)
        native = C.WinDLL("ntdll", use_last_error=True)
        security = C.WinDLL("advapi32", use_last_error=True)
        self._open_root = bind(kernel, "CreateFileW", [W.LPCWSTR, ULONG, ULONG, VOID, ULONG, ULONG, HANDLE], HANDLE)
        self.close = bind(kernel, "CloseHandle", [HANDLE], BOOL)
        self._free = bind(kernel, "LocalFree", [VOID], VOID)
        self._drive = bind(kernel, "GetDriveTypeW", [W.LPCWSTR], ULONG)
        self._volume = bind(kernel, "GetVolumeInformationByHandleW", [HANDLE, W.LPWSTR, ULONG, PTR(ULONG), PTR(ULONG), PTR(ULONG), W.LPWSTR, ULONG], BOOL)
        self._stat = bind(kernel, "GetFileInformationByHandle", [HANDLE, PTR(FileInfo)], BOOL)
        self._disposition = bind(kernel, "SetFileInformationByHandle", [HANDLE, C.c_int, VOID, ULONG], BOOL)
        self._write = bind(kernel, "WriteFile", [HANDLE, VOID, ULONG, PTR(ULONG), VOID], BOOL)
        self._read = bind(kernel, "ReadFile", [HANDLE, VOID, ULONG, PTR(ULONG), VOID], BOOL)
        self._flush = bind(kernel, "FlushFileBuffers", [HANDLE], BOOL)
        self._seek = bind(kernel, "SetFilePointerEx", [HANDLE, C.c_longlong, VOID, ULONG], BOOL)
        self._process = bind(kernel, "GetCurrentProcess", [], HANDLE)
        self._create = bind(native, "NtCreateFile", [PTR(HANDLE), ULONG, PTR(ObjectAttributes), PTR(IoStatus), VOID, ULONG, ULONG, ULONG, ULONG, VOID, ULONG], W.LONG)
        self._set = bind(native, "NtSetInformationFile", [HANDLE, PTR(IoStatus), VOID, ULONG, ULONG], W.LONG)
        self._error = bind(native, "RtlNtStatusToDosError", [W.LONG], ULONG)
        self._token = bind(security, "OpenProcessToken", [HANDLE, ULONG, PTR(HANDLE)], BOOL)
        self._token_info = bind(security, "GetTokenInformation", [HANDLE, C.c_int, VOID, ULONG, PTR(ULONG)], BOOL)
        self._sid_text = bind(security, "ConvertSidToStringSidW", [VOID, PVOID], BOOL)
        self._descriptor = bind(security, "ConvertStringSecurityDescriptorToSecurityDescriptorW", [W.LPCWSTR, ULONG, PVOID, VOID], BOOL)
        self._security = bind(security, "GetSecurityInfo", [HANDLE, C.c_int, ULONG, PVOID, PVOID, PVOID, PVOID, PVOID], ULONG)
        self._control = bind(security, "GetSecurityDescriptorControl", [VOID, PTR(USHORT), PTR(ULONG)], BOOL)
        self._get_ace = bind(security, "GetAce", [VOID, ULONG, PVOID], BOOL)
        self.user = self.current_user()

    def sid(self, pointer):
        text = VOID()
        check(self._sid_text(pointer, C.byref(text)))
        try:
            return C.wstring_at(text)
        finally:
            self._free(text)

    def current_user(self):
        token = HANDLE()
        check(self._token(self._process(), 8, C.byref(token)))
        try:
            size = ULONG()
            self._token_info(token, 1, None, 0, C.byref(size))
            if not size.value:
                raise C.WinError(C.get_last_error())
            info = C.create_string_buffer(size.value)
            check(self._token_info(token, 1, info, size, C.byref(size)))
            return self.sid(C.cast(info, PVOID)[0])
        finally:
            self.close(token)

    @contextmanager
    def private_descriptor(self):
        descriptor = VOID()
        sddl = f"O:{self.user}D:P(A;;FA;;;{self.user})"
        check(self._descriptor(sddl, 1, C.byref(descriptor), None))
        try:
            yield descriptor
        finally:
            self._free(descriptor)

    def is_private(self, handle):
        owner, acl, descriptor = VOID(), VOID(), VOID()
        error = self._security(handle, 1, 5, C.byref(owner), None, C.byref(acl), None, C.byref(descriptor))
        if error:
            raise C.WinError(error)
        try:
            if not owner or not acl or self.sid(owner) != self.user:
                return False
            control, revision = USHORT(), ULONG()
            check(self._control(descriptor, C.byref(control), C.byref(revision)))
            if not control.value & 0x1000 or Acl.from_address(acl.value).count != 1:
                return False
            ace_pointer = VOID()
            check(self._get_ace(acl, 0, C.byref(ace_pointer)))
            ace = AllowAce.from_address(ace_pointer.value)
            return (ace.kind == 0 and ace.flags == 0 and ace.mask == 0x1F01FF
                    and self.sid(ace_pointer.value + AllowAce.sid.offset) == self.user)
        finally:
            self._free(descriptor)

    def open_volume(self, anchor):
        if self._drive(anchor) != 3:
            raise OSError("requires a fixed local drive")
        handle = self._open_root(anchor, DIRECTORY_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, None, 3, 0x02200000, None)
        if handle == VOID(-1).value:
            raise C.WinError(C.get_last_error())
        try:
            filesystem = C.create_unicode_buffer(32)
            check(self._volume(handle, None, 0, None, None, None, filesystem, len(filesystem)))
            if filesystem.value != "NTFS":
                raise OSError("requires local NTFS")
        except BaseException:
            self.close(handle)
            raise
        return handle

    def relative(self, root, name, access, *, directory, create=False, descriptor=None, share=FILE_SHARE_READ):
        encoded = name.encode("utf-16-le")
        buffer = C.create_string_buffer(encoded + b"\0\0")
        filename = UnicodeString(len(encoded), len(encoded) + 2, C.addressof(buffer))
        attributes = ObjectAttributes(C.sizeof(ObjectAttributes), root, C.pointer(filename), 0x1040, descriptor, None)
        handle, status = HANDLE(), IoStatus()
        options = 0x20 | (0x1 if directory else 0x40)
        result = self._create(C.byref(handle), access, C.byref(attributes), C.byref(status), None, 0,
                              share, FILE_CREATE if create else FILE_OPEN, options, None, 0)
        if result:
            raise C.WinError(self._error(result))
        return handle.value

    def info(self, handle):
        result = FileInfo()
        check(self._stat(handle, C.byref(result)))
        return result

    def rename(self, handle, root, name):
        encoded = name.encode("utf-16-le")
        buffer = C.create_string_buffer(C.sizeof(RenameInfo) + len(encoded))
        rename = RenameInfo.from_buffer(buffer)
        rename.root = root
        rename.length = len(encoded)
        C.memmove(C.addressof(buffer) + RenameInfo.name.offset, encoded, len(encoded))
        status = IoStatus()
        result = self._set(handle, C.byref(status), buffer, len(buffer), FILE_INFO_RENAME)
        if result:
            raise C.WinError(self._error(result))

    def delete(self, handle):
        delete = W.BOOLEAN(1)
        check(self._disposition(handle, 4, C.byref(delete), C.sizeof(delete)))

    def write_and_check(self, handle, data):
        size = ULONG()
        check(self._write(handle, data, len(data), C.byref(size), None))
        if size.value != len(data):
            raise OSError("short artifact write")
        check(self._flush(handle))
        self.check_bytes(handle, data)

    def check_bytes(self, handle, data):
        size = ULONG()
        buffer = C.create_string_buffer(len(data) + 1)
        check(self._seek(handle, 0, None, 0))
        check(self._read(handle, buffer, len(buffer), C.byref(size), None))
        if buffer.raw[:size.value] != data:
            raise OSError("artifact readback mismatch")


def exercise():
    api = NativeFiles()
    with tempfile.TemporaryDirectory() as scratch, ExitStack() as stack:
        root = Path(scratch).resolve()
        parent = api.open_volume(root.anchor)
        stack.callback(api.close, parent)
        for name in root.parts[1:]:
            parent = api.relative(parent, name, DIRECTORY_READ, directory=True, share=3)
            stack.callback(api.close, parent)
            assert not api.info(parent).attributes & FILE_ATTRIBUTE_REPARSE_POINT
        with api.private_descriptor() as descriptor:
            safe = api.relative(parent, "private", DIRECTORY_READ | READ_CONTROL, directory=True, create=True, descriptor=descriptor)
            stack.callback(api.close, safe)
            assert api.is_private(safe)
            private_path = root / "private"
            try:
                private_path.rename(root / "moved-private")
            except OSError as exc:
                assert exc.winerror in (5, 32, 33), exc
            else:
                raise AssertionError("native pin allowed a parent rename")
            redirected = root / "redirected"
            redirected.symlink_to(private_path, target_is_directory=True)
            try:
                alias = api.relative(parent, "redirected", DIRECTORY_READ, directory=True)
            except OSError:
                pass
            else:
                api.close(alias)
                raise AssertionError("native relative open followed a reparse point")
            stage = api.relative(safe, "stage", DIRECTORY_READ | READ_CONTROL | DELETE, directory=True, create=True, descriptor=descriptor)
            stack.callback(api.close, stage)
            assert api.is_private(stage)
            child_access = FILE_READ_DATA | FILE_WRITE_DATA | READ_CONTROL | DELETE | SYNCHRONIZE
            child = api.relative(stage, "report.md", child_access, directory=False, create=True, descriptor=descriptor, share=0)
            try:
                assert api.is_private(child)
                api.write_and_check(child, b"synthetic report\n")
            finally:
                api.close(child)
            existing = root / "private" / "existing"
            existing.mkdir()
            sentinel = existing / "sentinel.txt"
            sentinel.write_bytes(b"pre-existing directory")
            try:
                api.rename(stage, safe, "existing")
            except FileExistsError:
                pass
            else:
                raise AssertionError("existing directory was replaced")
            assert sentinel.read_bytes() == b"pre-existing directory"
            api.rename(stage, safe, "published")
            assert not (root / "private" / "stage").exists()
            assert (root / "private" / "published" / "report.md").read_bytes() == b"synthetic report\n"
            child = api.relative(stage, "report.md", child_access, directory=False, share=0)
            try:
                api.delete(child)
            finally:
                api.close(child)
            api.delete(stage)
        stack.close()
        assert not (root / "private" / "published").exists()
        assert sentinel.read_bytes() == b"pre-existing directory"
        print("NTFS: owner-only ACL, reparse refusal, rename pin, no-replace publish and handle cleanup passed")


if __name__ == "__main__":
    exercise()
