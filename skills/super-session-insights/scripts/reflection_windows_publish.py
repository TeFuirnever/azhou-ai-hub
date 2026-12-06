"""Publish reflection artifacts with local Windows NTFS handles."""

import ctypes as C
from ctypes import wintypes as W
from contextlib import ExitStack, contextmanager
from pathlib import Path
import os
import re
import secrets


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
FILE_INFO_DISPOSITION = 4
FILE_CREATED = 2
OBJECT_NO_REPARSE = 0x1040
FILE_SYNCHRONOUS_IO = 0x20
FILE_DIRECTORY = 0x1
FILE_NON_DIRECTORY = 0x40
DRIVE_FIXED = 3
FILE_ALL_ACCESS = 0x1F01FF
PROTECTED_DACL = 0x1000
ARTIFACTS = frozenset({"evidence.json", "reflection.json", "report.md", "receipt.json"})
RESERVED_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³])", re.I)


class PublicationError(Exception):
    pass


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
        self._final_path = bind(kernel, "GetFinalPathNameByHandleW", [HANDLE, W.LPWSTR, ULONG, ULONG], ULONG)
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
            if not control.value & PROTECTED_DACL or Acl.from_address(acl.value).count != 1:
                return False
            ace_pointer = VOID()
            check(self._get_ace(acl, 0, C.byref(ace_pointer)))
            ace = AllowAce.from_address(ace_pointer.value)
            return (ace.kind == 0 and ace.flags == 0 and ace.mask == FILE_ALL_ACCESS
                    and self.sid(ace_pointer.value + AllowAce.sid.offset) == self.user)
        finally:
            self._free(descriptor)

    def open_volume(self, anchor):
        if self._drive(anchor) != DRIVE_FIXED:
            raise PublicationError("secure Windows publication requires local NTFS")
        handle = self._open_root(anchor, DIRECTORY_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, None, 3, 0x02200000, None)
        if handle == VOID(-1).value:
            raise C.WinError(C.get_last_error())
        try:
            filesystem = C.create_unicode_buffer(32)
            check(self._volume(handle, None, 0, None, None, None, filesystem, len(filesystem)))
            if filesystem.value != "NTFS":
                raise PublicationError("secure Windows publication requires local NTFS")
            location = C.create_unicode_buffer(128)
            length = self._final_path(handle, location, len(location), 9)
            if not length or length >= len(location) or not re.fullmatch(
                r"\\\\\?\\Volume\{[0-9a-fA-F-]{36}\}\\", location.value,
            ):
                raise PublicationError("secure Windows publication requires a direct local volume path")
            self.identity(handle, directory=True)
        except BaseException:
            self.close(handle)
            raise
        return handle

    def relative(self, root, name, access, *, directory, create=False, descriptor=None, share=FILE_SHARE_READ):
        encoded = component(name)
        buffer = C.create_string_buffer(encoded + b"\0\0")
        filename = UnicodeString(len(encoded), len(encoded) + 2, C.addressof(buffer))
        attributes = ObjectAttributes(C.sizeof(ObjectAttributes), root, C.pointer(filename), OBJECT_NO_REPARSE, descriptor, None)
        handle, status = HANDLE(), IoStatus()
        options = FILE_SYNCHRONOUS_IO | (FILE_DIRECTORY if directory else FILE_NON_DIRECTORY)
        result = self._create(C.byref(handle), access, C.byref(attributes), C.byref(status), None, 0,
                              share, FILE_CREATE if create else FILE_OPEN, options, None, 0)
        if result:
            if handle.value:
                self.close(handle)
            raise C.WinError(self._error(result))
        if not handle.value:
            raise PublicationError("Windows did not return a file handle")
        if create and status.information != FILE_CREATED:
            self.close(handle)
            raise PublicationError("Windows did not confirm exclusive creation")
        return handle.value

    def info(self, handle):
        result = FileInfo()
        check(self._stat(handle, C.byref(result)))
        return result

    def identity(self, handle, *, directory):
        info = self.info(handle)
        if info.attributes & FILE_ATTRIBUTE_REPARSE_POINT or bool(info.attributes & FILE_ATTRIBUTE_DIRECTORY) != directory:
            raise PublicationError("unsafe Windows output path component")
        if not directory and info.links != 1:
            raise PublicationError("Windows artifact is not a singly linked file")
        return info.volume, info.index_high, info.index_low

    def rename(self, handle, name):
        encoded = component(name)
        buffer = C.create_string_buffer(C.sizeof(RenameInfo) + len(encoded))
        rename = RenameInfo.from_buffer(buffer)
        rename.length = len(encoded)
        C.memmove(C.addressof(buffer) + RenameInfo.name.offset, encoded, len(encoded))
        status = IoStatus()
        result = self._set(handle, C.byref(status), buffer, len(buffer), FILE_INFO_RENAME)
        if result:
            raise C.WinError(self._error(result))

    def delete(self, handle):
        delete = W.BOOLEAN(1)
        check(self._disposition(handle, FILE_INFO_DISPOSITION, C.byref(delete), C.sizeof(delete)))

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


def component(name):
    encoded = name.encode("utf-16-le")
    if (
        not name or len(encoded) > 510 or name.endswith((".", " "))
        or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in name)
        or RESERVED_NAME.fullmatch(name.split(".", 1)[0].rstrip())
    ):
        raise PublicationError("unsafe Windows output path component")
    return encoded


def output_path(raw):
    requested = Path(raw)
    if ".." in requested.parts or not requested.name:
        raise PublicationError("unsafe Windows output path")
    if requested.anchor and not re.fullmatch(r"[a-zA-Z]:\\", requested.anchor):
        raise PublicationError("secure Windows publication requires a direct local volume path")
    destination = requested.absolute()
    if not re.fullmatch(r"[a-zA-Z]:\\", destination.anchor):
        raise PublicationError("secure Windows publication requires a direct local volume path")
    for name in destination.parts[1:]:
        component(name)
    return destination


def pin_parent(api, directory, stack):
    handle = api.open_volume(directory.anchor)
    stack.callback(api.close, handle)
    for name in directory.parts[1:-1]:
        handle = api.relative(handle, name, DIRECTORY_READ, directory=True, share=FILE_SHARE_READ | FILE_SHARE_WRITE)
        stack.callback(api.close, handle)
        api.identity(handle, directory=True)
    if len(directory.parts) == 1:
        raise PublicationError("Windows output parent must be a private directory within the volume")
    parent = api.relative(handle, directory.name, DIRECTORY_READ | READ_CONTROL, directory=True)
    stack.callback(api.close, parent)
    api.identity(parent, directory=True)
    require_private(api, parent)
    return parent


def require_private(api, handle):
    if not api.is_private(handle):
        raise PublicationError("Windows output requires an owner-only protected ACL")


def write_artifacts(api, stage, descriptor, files, owned):
    access = FILE_READ_DATA | FILE_WRITE_DATA | FILE_READ_ATTRIBUTES | READ_CONTROL | DELETE | SYNCHRONIZE
    for name, data in files.items():
        handle = api.relative(stage, name, access, directory=False, create=True, descriptor=descriptor, share=0)
        try:
            try:
                owned[name] = api.identity(handle, directory=False)
            except BaseException:
                api.delete(handle)
                raise
            require_private(api, handle)
            api.write_and_check(handle, data)
        finally:
            api.close(handle)


def verify_artifacts(api, stage, files, owned):
    access = FILE_READ_DATA | FILE_READ_ATTRIBUTES | READ_CONTROL | SYNCHRONIZE
    for name, data in files.items():
        handle = api.relative(stage, name, access, directory=False, share=FILE_SHARE_READ)
        try:
            if api.identity(handle, directory=False) != owned[name]:
                raise PublicationError("Windows staging artifact identity changed")
            require_private(api, handle)
            api.check_bytes(handle, data)
        finally:
            api.close(handle)


def discard_staging(api, stage, owned):
    complete = True
    for name, identity in reversed(owned.items()):
        try:
            handle = api.relative(stage, name, FILE_READ_ATTRIBUTES | DELETE | SYNCHRONIZE, directory=False, share=0)
            try:
                if api.identity(handle, directory=False) != identity:
                    complete = False
                    continue
                api.delete(handle)
            finally:
                api.close(handle)
        except FileNotFoundError:
            pass
        except (OSError, PublicationError):
            complete = False
    try:
        api.delete(stage)
    except OSError:
        complete = False
    return complete


def staging_absent(api, parent, name):
    try:
        handle = api.relative(parent, name, DIRECTORY_READ, directory=True)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    api.close(handle)
    return False


def publish(raw, files):
    if os.name != "nt" or set(files) != ARTIFACTS:
        raise PublicationError("secure Windows publication unavailable")
    destination = output_path(raw)
    try:
        api = NativeFiles()
    except (OSError, AttributeError):
        raise PublicationError("secure Windows publication unavailable") from None
    try:
        with ExitStack() as pins, api.private_descriptor() as descriptor:
            parent = pin_parent(api, destination.parent, pins)
            identity = api.identity(parent, directory=True)
            name = ".reflection-" + secrets.token_hex(12)
            stage = api.relative(
                parent, name, DIRECTORY_READ | READ_CONTROL | DELETE, directory=True, create=True, descriptor=descriptor,
            )
            owned = {}
            try:
                api.identity(stage, directory=True)
                require_private(api, stage)
                write_artifacts(api, stage, descriptor, files, owned)
                with ExitStack() as check_pins:
                    observed = pin_parent(api, destination.parent, check_pins)
                    if api.identity(observed, directory=True) != identity:
                        raise PublicationError("Windows output parent changed")
                require_private(api, stage)
                verify_artifacts(api, stage, files, owned)
                api.rename(stage, destination.name)
            except BaseException:
                discarded = discard_staging(api, stage, owned)
                api.close(stage)
                stage = None
                if not discarded or not staging_absent(api, parent, name):
                    raise PublicationError("Windows publication failed; private staging cleanup could not be confirmed") from None
                raise
            finally:
                if stage is not None:
                    api.close(stage)
    except FileExistsError:
        raise PublicationError("Windows reflection destination already exists") from None
    except OSError:
        raise PublicationError("Windows filesystem refused secure publication") from None
