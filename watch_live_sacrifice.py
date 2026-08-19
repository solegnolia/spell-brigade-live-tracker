"""Read-only live monitor for The Spell Brigade's sacrifice counter.

It opens the game's process with query/read permissions only. It does not write
to the process, save files, or the registry. To identify the live counter,
start it with the persisted counter value, then perform a Sacrifice objective.
"""

import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path
import struct
import sys
import time


PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
TH32CS_SNAPPROCESS = 0x00000002
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
MEM_MAPPED = 0x40000
PAGE_GUARD = 0x100
READABLE_WRITABLE = {0x04, 0x08, 0x40, 0x80}  # RW, WC, XRW, XWC


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
kernel32.VirtualQueryEx.restype = ctypes.c_size_t
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.ReadProcessMemory.restype = wintypes.BOOL


def game_pid():
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    try:
        entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        has_entry = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while has_entry:
            if entry.szExeFile.lower() == "thespellbrigade.exe":
                return entry.th32ProcessID
            has_entry = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    raise RuntimeError("TheSpellBrigade.exe is not running")


def read_bytes(process, address, length):
    buffer = (ctypes.c_ubyte * length)()
    received = ctypes.c_size_t()
    if not kernel32.ReadProcessMemory(process, ctypes.c_void_p(address), buffer, length, ctypes.byref(received)):
        return b""
    return bytes(buffer[:received.value])


def find_integer_addresses(process, value):
    needle = struct.pack("<i", value)
    address = 0
    upper_bound = (1 << 47) - 1  # user-mode address range on current 64-bit Windows
    found = []
    while address < upper_bound:
        info = MEMORY_BASIC_INFORMATION()
        queried = kernel32.VirtualQueryEx(process, ctypes.c_void_p(address), ctypes.byref(info), ctypes.sizeof(info))
        if not queried:
            address += 0x1000
            continue
        base = int(info.BaseAddress or 0)
        size = int(info.RegionSize)
        next_address = base + size
        if size and info.State == MEM_COMMIT and info.Type in (MEM_PRIVATE, MEM_MAPPED) and not (info.Protect & PAGE_GUARD) and (info.Protect & 0xFF) in READABLE_WRITABLE:
            offset = 0
            tail = b""
            while offset < size:
                block = read_bytes(process, base + offset, min(1024 * 1024, size - offset))
                if not block:
                    offset += 1024 * 1024
                    tail = b""
                    continue
                combined = tail + block
                start = 0
                while True:
                    at = combined.find(needle, start)
                    if at < 0:
                        break
                    found.append(base + offset - len(tail) + at)
                    start = at + 1
                tail = combined[-3:]
                offset += len(block)
        if next_address <= address:
            break
        address = next_address
    return found


def read_integer(process, address):
    data = read_bytes(process, address, 4)
    return struct.unpack("<i", data)[0] if len(data) == 4 else None


def main():
    parser = argparse.ArgumentParser(description="Read-only live sacrifice counter monitor")
    parser.add_argument("--value", type=int, default=380, help="current persisted sacrifice count (default: 380)")
    parser.add_argument("--seconds", type=int, default=45, help="watch duration after the scan")
    parser.add_argument("--log", help="optional path to append monitor output")
    args = parser.parse_args()

    def report(message):
        print(message, flush=True)
        if args.log:
            with Path(args.log).open("a", encoding="utf-8") as log_file:
                log_file.write(f"{message}\n")

    pid = game_pid()
    process = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not process:
        raise OSError(ctypes.get_last_error(), "OpenProcess failed")
    try:
        report(f"Read-only monitor attached to PID {pid}. Scanning for value {args.value}…")
        addresses = find_integer_addresses(process, args.value)
        report(f"Found {len(addresses)} candidate values. Perform a Sacrifice objective now.")
        values = {address: args.value for address in addresses}
        ends_at = time.monotonic() + args.seconds
        while time.monotonic() < ends_at:
            for address, previous in list(values.items()):
                current = read_integer(process, address)
                if current is None:
                    values.pop(address)
                elif current != previous:
                    report(f"{address:#x}: {previous} -> {current}")
                    values[address] = current
            time.sleep(0.25)
        report("Monitoring finished.")
    finally:
        kernel32.CloseHandle(process)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
