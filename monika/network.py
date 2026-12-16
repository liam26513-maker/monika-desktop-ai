"""Network scan and speed-up. Honest limit: the line speed is what the provider gives. What the PC can fix is the DNS
(how fast pages start), a stale DNS cache, and knowing which programs are eating the bandwidth."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import struct
import subprocess
import time
import urllib.request
from pathlib import Path

DNS = {"Cloudflare": ("1.1.1.1", "1.0.0.1", "2606:4700:4700::1111", "2606:4700:4700::1001"),
       "Google": ("8.8.8.8", "8.8.4.4", "2001:4860:4860::8888", "2001:4860:4860::8844"),
       "Quad9": ("9.9.9.9", "149.112.112.112", "2620:fe::fe", "2620:fe::9")}
_NOWINDOW = 0x08000000
_NET = r"(rete|internet|connessione|wi-?fi)"


def wanted(text: str) -> str | None:
    """-> "scan", "restore" or None."""
    t = text.lower()
    if re.search(rf"\bripristina\b.{{0,20}}\b({_NET}|dns)\b", t):
        return "restore"
    if re.search(rf"\b(scansion|velocizz|ottimizz|controll|analizz)\w*\b.{{0,25}}\b{_NET}\b|\b{_NET}\b.{{0,15}}\b(lent\w*|non va|va piano)", t):
        return "scan"
    return None


def ping_ms(host: str = "1.1.1.1", port: int = 443, tries: int = 3) -> float | None:
    """Time to open a connection (no administrator needed, unlike ping). None = unreachable."""
    times = []
    for _ in range(tries):
        start = time.perf_counter()
        try:
            socket.create_connection((host, port), timeout=2).close()
        except OSError:
            continue
        times.append((time.perf_counter() - start) * 1000)
    return sorted(times)[len(times) // 2] if times else None


def dns_ms(server: str, names=("google.com", "wikipedia.org", "microsoft.com", "youtube.com", "github.com")) -> float | None:
    """Median time this resolver takes to answer. None = never answered."""
    times, answered = [], False
    with socket.socket(socket.AF_INET6 if ":" in server else socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(1)
        for i, name in enumerate(names):
            query = (struct.pack(">6H", 0x4D00 + i, 0x0100, 1, 0, 0, 0)
                     + b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack(">2H", 1, 1))
            start = time.perf_counter()
            try:
                s.sendto(query, (server, 53))
                while s.recv(512)[:2] != query[:2]:
                    pass
            except OSError:
                times.append(1000.0)
                continue
            answered = True
            times.append((time.perf_counter() - start) * 1000)
    return sorted(times)[len(times) // 2] if answered else None


def _ps(command: str, timeout: int = 40) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, errors="replace",
                          timeout=timeout, creationflags=_NOWINDOW).stdout


_LINK = r"""$r = Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object {$_.RouteMetric + $_.InterfaceMetric} | Select-Object -First 1
$a = Get-NetAdapter -InterfaceIndex $r.ifIndex
$s = (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\$($a.InterfaceGuid)").NameServer
[pscustomobject]@{index=$r.ifIndex; name=$a.Name; device=$a.InterfaceDescription; speed=$a.LinkSpeed; static="$s";
 dns=@((Get-DnsClientServerAddress -InterfaceIndex $r.ifIndex -AddressFamily IPv4).ServerAddresses)} | ConvertTo-Json -Compress"""


def link() -> dict:
    """The adapter that carries the internet, with its DNS servers. {} when there is none."""
    try:
        return json.loads(_ps(_LINK))
    except (ValueError, OSError, subprocess.SubprocessError):
        return {}


def wifi_signal() -> int | None:
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, errors="replace",
                             timeout=15, creationflags=_NOWINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(?:Signal|Segnale)\s*:\s*(\d+)\s*%", out)
    return int(m[1]) if m else None


def usage(seconds: float = 4) -> tuple[float, list[str]]:
    """-> (Mbit/s in use right now, the programs most active meanwhile: an estimate from their I/O)."""
    import psutil

    def sample():
        out = {}
        for p in psutil.process_iter(["name", "io_counters"]):
            if p.info["io_counters"] and p.pid > 4:
                out[p.pid] = (p.info["name"], p.info["io_counters"].other_bytes)
        return out

    n0, p0 = psutil.net_io_counters(), sample()
    time.sleep(seconds)
    n1, p1 = psutil.net_io_counters(), sample()
    mbps = (n1.bytes_recv + n1.bytes_sent - n0.bytes_recv - n0.bytes_sent) * 8 / seconds / 1e6
    by_name: dict[str, int] = {}
    for pid, (name, total) in p1.items():
        if pid in p0:
            by_name[name] = by_name.get(name, 0) + total - p0[pid][1]
    return mbps, [n for n, b in sorted(by_name.items(), key=lambda x: -x[1]) if b > 200_000][:3]


def speed_mbps(size: int = 8_000_000) -> float | None:
    """Download test against Cloudflare. Uses `size` bytes of traffic."""
    req = urllib.request.Request(f"https://speed.cloudflare.com/__down?bytes={size}", headers={"User-Agent": "Mozilla/5.0"})
    start, got = time.perf_counter(), 0
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            while chunk := r.read(1 << 16):
                got += len(chunk)
                if time.perf_counter() - start > 15:   # a very slow line must not keep her busy for minutes
                    break
    except OSError:
        return None
    return got * 8 / (time.perf_counter() - start) / 1e6


def scan(full: bool = True) -> dict:
    """`full` adds the download test; the automatic check skips it, not to eat mobile data."""
    info = link()
    mbps_now, hogs = usage()
    current = (info.get("dns") or [None])[0]
    return {"link": info, "wifi": wifi_signal(), "ping": ping_ms(), "used": mbps_now, "hogs": hogs,
            "dns_now": dns_ms(current) if current else None,
            "dns": {name: dns_ms(ips[0]) for name, ips in DNS.items()},
            "speed": speed_mbps() if full else None}


def best(report: dict) -> tuple[str, float] | None:
    """The public resolver worth switching to, only if clearly faster than the current one."""
    found = [(ms, name) for name, ms in report["dns"].items() if ms is not None]
    if not found or not report["link"]:
        return None
    ms, name = min(found)
    now = report["dns_now"]
    if report["link"].get("dns", [None])[0] in DNS[name]:
        return None
    return (name, ms) if now is None or (ms < now * 0.7 and now - ms >= 8) else None


def describe(report: dict) -> str:
    f = lambda v, unit: "non risponde" if v is None else f"{v:.0f} {unit}"   # noqa: E731
    info = report["link"]
    speed = str(info.get("speed") or "")
    speed = "" if speed.startswith("0 ") else f", {speed}"   # phone tethering reports "0 bps"
    lines = [f"Collegamento: {info.get('name', 'nessuno')} ({info.get('device', '?')}{speed})"]
    if report["wifi"] is not None:
        lines.append(f"Segnale Wi-Fi: {report['wifi']}%" + (" (debole: avvicinati al router o usa il cavo)" if report["wifi"] < 50 else ""))
    lines.append(f"Ritardo verso internet: {f(report['ping'], 'ms')}")
    if report["speed"] is not None:
        lines.append(f"Velocità in download: {report['speed']:.1f} Mbit/s"
                     + (" (misurata mentre altro usava la linea)" if report["used"] > 2 else ""))
    lines.append(f"DNS attuale: {f(report['dns_now'], 'ms')}; " + ", ".join(f"{n} {f(v, 'ms')}" for n, v in report["dns"].items()))
    if report["used"] > 2:
        lines.append(f"Ora qualcosa sta usando {report['used']:.1f} Mbit/s" + (f": forse {', '.join(report['hogs'])}" if report["hogs"] else ""))
    return "\n".join(lines)


def flush() -> bool:
    """Empty the DNS cache (no administrator needed)."""
    try:
        return subprocess.run(["ipconfig", "/flushdns"], capture_output=True, timeout=20, creationflags=_NOWINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _elevated(command: str) -> None:
    """Run one PowerShell command as administrator: Windows asks the player for permission."""
    _ps(f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile','-Command','{command}'", 120)


def set_dns(index: int, servers, backup: Path) -> bool:
    """Switch the DNS, remembering the original setting. -> True only if it really changed."""
    ips = [str(ipaddress.ip_address(x)) for x in servers]
    if not backup.exists():   # keep the very first setting, not one of ours
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_text(json.dumps({"index": int(index), "static": link().get("static", "")}), encoding="utf-8")
    _elevated(f"Set-DnsClientServerAddress -InterfaceIndex {int(index)} -ServerAddresses {','.join(ips)}")
    return (link().get("dns") or [None])[0] == ips[0]


def restore(backup: Path) -> bool:
    try:
        old = json.loads(backup.read_text(encoding="utf-8"))
        ips = [str(ipaddress.ip_address(x)) for x in re.split(r"[,\s]+", old["static"]) if x]
        how = f"-ServerAddresses {','.join(ips)}" if ips else "-ResetServerAddresses"
        index = int(old["index"])
    except (OSError, ValueError, KeyError):
        return False
    _elevated(f"Set-DnsClientServerAddress -InterfaceIndex {index} {how}")
    now = link()
    done = bool(now) and now.get("static", "") == old["static"]
    if done:
        backup.unlink()
    return done
