"""System desktop interfaces catalog and active-interface storage for R-Layers."""
import importlib.util
import json
import os
import platform
import shutil
import tempfile
import time
from pathlib import Path

from layer import DEFAULT_CACHE

DEFAULT_INTERFACE = "rlayers-lite"

# Built-in and external lightweight system interfaces that sit above the kernel.
INTERFACES = (
    {
        "id": "rlayers-lite",
        "name": "R-Layers Lite Shell",
        "kind": "builtin",
        "license": "MIT",
        "credit": "R-Layers",
        "source_url": "https://github.com/aziz-ex/R-Layers",
        "platforms": ("Linux", "Windows", "Darwin"),
        "executable": (),
        "apt_package": "",
        "description_en": "Built-in ultra-lightweight desktop shell and instant app launcher (no browser needed).",
        "description_ar": "واجهة نظام خفيفة وسريعة مدمجة ومشغّل تطبيقات فوري بدون متصفح.",
    },
    {
        "id": "openbox",
        "name": "Openbox",
        "kind": "external",
        "license": "GPL-2.0",
        "credit": "Openbox Contributors",
        "source_url": "https://github.com/danakj/openbox",
        "platforms": ("Linux",),
        "executable": ("openbox", "openbox-session"),
        "apt_package": "openbox",
        "description_en": "Minimal, fast stacking window manager for X11.",
        "description_ar": "مدير نوافذ خفيف جدًا وسريع لبيئة X11.",
    },
    {
        "id": "i3",
        "name": "i3",
        "kind": "external",
        "license": "BSD-3-Clause",
        "credit": "i3 Contributors",
        "source_url": "https://github.com/i3/i3",
        "platforms": ("Linux",),
        "executable": ("i3",),
        "apt_package": "i3",
        "description_en": "Lightweight keyboard-driven tiling window manager for X11.",
        "description_ar": "مدير نوافذ تقسيمي سريع يعتمد على لوحة المفاتيح لبيئة X11.",
    },
    {
        "id": "sway",
        "name": "Sway",
        "kind": "external",
        "license": "MIT",
        "credit": "Sway Contributors",
        "source_url": "https://github.com/swaywm/sway",
        "platforms": ("Linux",),
        "executable": ("sway",),
        "apt_package": "sway",
        "description_en": "Lightweight Wayland tiling compositor compatible with i3.",
        "description_ar": "واجهة Wayland تقسيمية خفيفة وسريعة متوافقة مع i3.",
    },
    {
        "id": "xfce",
        "name": "XFCE",
        "kind": "external",
        "license": "GPL-2.0",
        "credit": "Xfce Development Team",
        "source_url": "https://github.com/xfce-mirror/xfce4-session",
        "platforms": ("Linux",),
        "executable": ("xfce4-session", "startxfce4"),
        "apt_package": "xfce4",
        "description_en": "Fast, traditional lightweight desktop environment for Unix-like systems.",
        "description_ar": "بيئة سطح مكتب تقليدية خفيفة وسريعة لأنظمة لينكس.",
    },
    {
        "id": "lxqt",
        "name": "LXQt",
        "kind": "external",
        "license": "LGPL-2.1",
        "credit": "LXQt Team",
        "source_url": "https://github.com/lxqt/lxqt-session",
        "platforms": ("Linux",),
        "executable": ("lxqt-session", "startlxqt"),
        "apt_package": "lxqt",
        "description_en": "Lightweight modular Qt desktop environment.",
        "description_ar": "بيئة سطح مكتب Qt خفيفة ومنخفضة استهلاك الموارد.",
    },
)


def _cache_path(cache_dir=None):
    return Path(cache_dir or os.environ.get("RLAYERS_CACHE_DIR") or DEFAULT_CACHE).expanduser().resolve()


def _config_path(cache_dir=None):
    return _cache_path(cache_dir) / "interface.json"


def get_interface(interface_id):
    if not isinstance(interface_id, str):
        raise ValueError("Interface ID must be text.")
    key = interface_id.strip().casefold()
    for item in INTERFACES:
        if item["id"].casefold() == key or item["name"].casefold() == key:
            return dict(item)
    raise ValueError(f"Unknown system interface: '{interface_id}'")


def detect_interface(interface_id, system=None):
    spec = get_interface(interface_id)
    system = system or platform.system()
    if system not in spec["platforms"]:
        return False
    if spec["kind"] == "builtin":
        return importlib.util.find_spec("tkinter") is not None
    return any(shutil.which(cmd) for cmd in spec["executable"])


def interface_install_command(interface_id, system=None):
    spec = get_interface(interface_id)
    system = system or platform.system()
    if spec["kind"] == "builtin":
        raise ValueError(f"'{spec['name']}' is built into R-Layers and needs no external installer.")
    if system == "Linux" and spec["apt_package"]:
        return ["apt-get", "install", "--", spec["apt_package"]]
    raise ValueError(
        f"No automatic installer for interface '{spec['name']}' on {system}. "
        "External desktop environments target Linux systems."
    )


def interface_installation_status(interface_id, system=None):
    try:
        command = interface_install_command(interface_id, system)
    except ValueError:
        return {"supported": False, "available": False, "manager": "", "command": []}
    return {
        "supported": True,
        "available": bool(shutil.which(command[0])),
        "manager": command[0],
        "command": command,
    }


def get_active_interface(cache_dir=None):
    path = _config_path(cache_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("active"), str):
            return get_interface(data["active"])["id"]
    except (OSError, ValueError):
        pass
    return DEFAULT_INTERFACE


def set_active_interface(interface_id, cache_dir=None):
    spec = get_interface(interface_id)
    cache = _cache_path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / "interface.json"
    fd, temporary = tempfile.mkstemp(prefix=".interface-", suffix=".tmp", dir=cache)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"active": spec["id"]}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        for attempt in range(20):
            try:
                os.replace(temporary, target)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.025)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return spec["id"]


def list_interfaces(cache_dir=None, system=None):
    system = system or platform.system()
    active_id = get_active_interface(cache_dir)
    result = []
    for spec in INTERFACES:
        result.append({
            "id": spec["id"],
            "name": spec["name"],
            "kind": spec["kind"],
            "license": spec["license"],
            "credit": spec["credit"],
            "source_url": spec["source_url"],
            "platforms": list(spec["platforms"]),
            "supported_on_system": system in spec["platforms"],
            "available": detect_interface(spec["id"], system=system),
            "active": spec["id"] == active_id,
            "description_en": spec["description_en"],
            "description_ar": spec["description_ar"],
            "installation": interface_installation_status(spec["id"], system=system),
        })
    return result
