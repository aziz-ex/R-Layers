"""R-Layers Lite Shell: a fast, zero-dependency native desktop interface built on Tkinter."""
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

from interfaces import get_active_interface, list_interfaces, set_active_interface
from layer import PackageAbstractionLayer
from version import __version__

THEMES = {
    "dark": {
        "bg": "#0E1318",
        "panel": "#151C24",
        "card": "#19222C",
        "card_hover": "#1F2A36",
        "line": "#273341",
        "ink": "#EAF0F6",
        "mute": "#8D9AA8",
        "acc": "#3DB5C2",
        "acc_hover": "#55C7D4",
        "acc_ink": "#071316",
        "ok": "#4EC986",
        "warn": "#E8B35A",
        "input_bg": "#111820",
    },
    "light": {
        "bg": "#F4F7FA",
        "panel": "#FFFFFF",
        "card": "#FFFFFF",
        "card_hover": "#F0F4F8",
        "line": "#DCE3EB",
        "ink": "#141D26",
        "mute": "#5B6774",
        "acc": "#0E7C86",
        "acc_hover": "#0A646C",
        "acc_ink": "#FFFFFF",
        "ok": "#16794B",
        "warn": "#A66A00",
        "input_bg": "#FFFFFF",
    },
}

TEXT = {
    "en": {
        "brand": "R-Layers Lite",
        "search_hint": "Search apps (Enter to launch)…",
        "tab_all": "All Apps",
        "tab_installed": "Installed",
        "tab_interfaces": "System Interfaces",
        "scan": "Detect Apps",
        "terminal": "Terminal",
        "open": "Open",
        "link": "Link App",
        "installed": "Ready",
        "not_installed": "Not detected",
        "source_ok": "Source",
        "active": "Active",
        "builtin": "Built-in",
        "available": "Available",
        "unavailable": "Not installed",
        "linux_only": "Linux only",
        "set_active": "Set Default",
        "status_ready": "Ready — press / to search, F5 to scan apps.",
        "status_scanned": "Installed apps scan complete.",
        "status_launched": "Launched {name}.",
        "status_linked": "Linked {name}.",
        "status_iface": "Default system interface set to {name}.",
        "status_no_term": "No system terminal executable was found.",
        "status_no_match": "No matching installed app to launch.",
        "empty_apps": "No matching applications.",
        "install_cmd": "Install:",
        "summary": "{installed}/{total} apps ready · Interface: {iface}",
        "pick_title": "Select executable for {name}",
        "lang_btn": "عربي",
    },
    "ar": {
        "brand": "R-Layers خفيفة",
        "search_hint": "ابحث عن تطبيق (Enter للتشغيل)…",
        "tab_all": "كل التطبيقات",
        "tab_installed": "المثبّتة",
        "tab_interfaces": "واجهات النظام",
        "scan": "اكتشاف التطبيقات",
        "terminal": "الطرفية",
        "open": "فتح",
        "link": "ربط تطبيق",
        "installed": "جاهز",
        "not_installed": "غير مكتشف",
        "source_ok": "بمصدر",
        "active": "نشطة",
        "builtin": "مدمجة",
        "available": "متوفرة",
        "unavailable": "غير مثبّتة",
        "linux_only": "للينكس فقط",
        "set_active": "تعيين كافتراضية",
        "status_ready": "جاهز — اضغط / للبحث، وF5 لاكتشاف التطبيقات.",
        "status_scanned": "اكتمل اكتشاف التطبيقات المثبّتة.",
        "status_launched": "تم تشغيل {name}.",
        "status_linked": "تم ربط {name}.",
        "status_iface": "تم تعيين واجهة النظام الافتراضية إلى {name}.",
        "status_no_term": "لم يُعثر على برنامج طرفية في النظام.",
        "status_no_match": "لا يوجد تطبيق مثبّت مطابق للتشغيل.",
        "empty_apps": "لا توجد تطبيقات مطابقة.",
        "install_cmd": "أمر التثبيت:",
        "summary": "الجاهز: {installed}/{total} · الواجهة: {iface}",
        "pick_title": "اختر ملف التشغيل لتطبيق {name}",
        "lang_btn": "EN",
    },
}


def open_terminal_command(system=None):
    """Return a fixed argument list to open a native terminal without shell=True."""
    system = system or platform.system()
    if system == "Windows":
        for candidate in ("wt.exe", "powershell.exe", "cmd.exe"):
            found = shutil.which(candidate)
            if found:
                return [found]
        return None
    if system == "Darwin":
        found = shutil.which("open")
        return [found, "-a", "Terminal"] if found else None
    for candidate in (
        "x-terminal-emulator", "alacritty", "foot", "kitty", "wezterm",
        "xfce4-terminal", "gnome-terminal", "konsole", "lxterminal", "xterm",
    ):
        found = shutil.which(candidate)
        if found:
            return [found]
    return None


def filter_apps(apps, mode="all", query=""):
    term = (query or "").strip().casefold()
    result = []
    for app in apps:
        if mode == "installed" and not app.get("installed"):
            continue
        if term:
            haystack = " ".join((
                app.get("name", ""),
                app.get("credit", ""),
                app.get("license", ""),
            )).casefold()
            if term not in haystack:
                continue
        result.append(app)
    return result


def build_shell_snapshot(manager, lang="en"):
    code = "ar" if str(lang).lower().startswith("ar") else "en"
    packages = manager.snapshot()
    apps = [
        {
            "name": name,
            "license": info.get("license", ""),
            "credit": info.get("credit_to", ""),
            "installed": bool(info.get("installed")),
            "source_downloaded": bool(info.get("source_downloaded")),
            "verified": bool(info.get("verified")),
            "executable": info.get("executable", ""),
            "protection": info.get("protection", "removable"),
        }
        for name, info in packages.items()
        if info.get("type") == "bundled_app"
    ]
    apps.sort(key=lambda item: (not item["installed"], item["name"].casefold()))
    active = get_active_interface(manager.cache_dir)
    interfaces = list_interfaces(manager.cache_dir)
    return {
        "version": __version__,
        "lang": code,
        "kernel": f"{platform.system()} {platform.release()} · {platform.machine()}",
        "apps": apps,
        "interfaces": interfaces,
        "active_interface": active,
    }


def launch_lite_shell(manager=None, lang="", fullscreen=False):
    """Launch the R-Layers Lite native desktop shell."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        print(f"Error: Tkinter is required for R-Layers Lite Shell: {exc}")
        return False

    manager = manager or PackageAbstractionLayer()
    if not lang:
        try:
            from rlayers_web import detect_system
            lang = detect_system().get("lang", "en")
        except Exception:
            lang = "en"
    initial_lang = "ar" if str(lang).lower().startswith("ar") else "en"

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"Error: Cannot open R-Layers Lite Shell (no graphical display): {exc}")
        return False

    app = LiteShellApp(root, manager, lang=initial_lang, fullscreen=fullscreen, filedialog_mod=filedialog)
    root.mainloop()
    return app.ok


class LiteShellApp:
    def __init__(self, root, manager, lang="en", fullscreen=False, filedialog_mod=None):
        import tkinter as tk

        self.tk = tk
        self.filedialog = filedialog_mod
        self.root = root
        self.manager = manager
        self.lang = "ar" if lang == "ar" else "en"
        self.theme_name = "dark"
        self.tab = "all"
        self.query = tk.StringVar(value="")
        self.status_text = tk.StringVar(value="")
        self.clock_text = tk.StringVar(value="")
        self.summary_text = tk.StringVar(value="")
        self.snapshot = build_shell_snapshot(self.manager, self.lang)
        self.ok = True

        root.title(f"R-Layers Lite v{__version__}")
        root.geometry("980x640")
        root.minsize(720, 480)
        if fullscreen:
            try:
                root.attributes("-fullscreen", True)
            except tk.TclError:
                pass

        self._font_title = ("Segoe UI", 12, "bold")
        self._font_card = ("Segoe UI", 11, "bold")
        self._font_body = ("Segoe UI", 9)
        self._font_small = ("Segoe UI", 8)
        self._font_mono = ("Consolas", 9)

        self._build_layout()
        self._bind_keys()
        self.set_status(self._t("status_ready"))
        self._apply_theme()
        self._refresh_data()
        self._tick_clock()

    def _t(self, key):
        return TEXT[self.lang].get(key, TEXT["en"].get(key, key))

    def _c(self, key):
        return THEMES[self.theme_name][key]

    def _build_layout(self):
        tk = self.tk
        # Top system bar
        self.topbar = tk.Frame(self.root, height=46, bd=0, highlightthickness=0)
        self.topbar.pack(fill="x", side="top")
        self.topbar.pack_propagate(False)

        self.brand_lbl = tk.Label(self.topbar, font=self._font_title, padx=14)
        self.brand_lbl.pack(side="left")

        self.kernel_lbl = tk.Label(self.topbar, font=self._font_small, padx=8, pady=3)
        self.kernel_lbl.pack(side="left", padx=(4, 8))

        self.clock_lbl = tk.Label(self.topbar, textvariable=self.clock_text, font=self._font_mono, padx=12)
        self.clock_lbl.pack(side="right")

        self.theme_btn = tk.Button(self.topbar, text="◐", width=3, relief="flat", bd=0, cursor="hand2",
                                   command=self.toggle_theme)
        self.theme_btn.pack(side="right", padx=3, pady=7)

        self.lang_btn = tk.Button(self.topbar, relief="flat", bd=0, padx=10, cursor="hand2",
                                  font=self._font_body, command=self.toggle_lang)
        self.lang_btn.pack(side="right", padx=3, pady=7)

        self.term_btn = tk.Button(self.topbar, relief="flat", bd=0, padx=10, cursor="hand2",
                                  font=self._font_body, command=self.open_terminal)
        self.term_btn.pack(side="right", padx=3, pady=7)

        self.scan_btn = tk.Button(self.topbar, relief="flat", bd=0, padx=12, cursor="hand2",
                                  font=self._font_body, command=self.scan_apps)
        self.scan_btn.pack(side="right", padx=(3, 8), pady=7)

        # Toolbar: tabs + search
        self.toolbar = tk.Frame(self.root, pady=12, padx=16)
        self.toolbar.pack(fill="x", side="top")

        self.tabs_frame = tk.Frame(self.toolbar)
        self.tabs_frame.pack(side="left")

        self.tab_buttons = {}
        for key in ("all", "installed", "interfaces"):
            button = tk.Button(self.tabs_frame, relief="flat", bd=0, padx=12, pady=5, cursor="hand2",
                               font=self._font_body, command=lambda k=key: self.select_tab(k))
            button.pack(side="left", padx=(0, 6))
            self.tab_buttons[key] = button

        self.search_frame = tk.Frame(self.toolbar, highlightthickness=1)
        self.search_frame.pack(side="right")
        self.search_entry = tk.Entry(self.search_frame, textvariable=self.query, width=30,
                                     relief="flat", bd=0, font=self._font_body)
        self.search_entry.pack(padx=10, pady=6)
        self.query.trace_add("write", lambda *_: self._render_content())

        # Scrollable main area
        self.body_wrap = tk.Frame(self.root)
        self.body_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        self.canvas = tk.Canvas(self.body_wrap, highlightthickness=0, bd=0)
        self.scrollbar = tk.Scrollbar(self.body_wrap, orient="vertical", command=self.canvas.yview)
        self.content = tk.Frame(self.canvas)
        self.content_window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.content.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.content_window, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        # Bottom status bar
        self.statusbar = tk.Frame(self.root, height=30)
        self.statusbar.pack(fill="x", side="bottom")
        self.statusbar.pack_propagate(False)

        self.status_lbl = tk.Label(self.statusbar, textvariable=self.status_text, font=self._font_small, padx=14)
        self.status_lbl.pack(side="left")

        self.summary_lbl = tk.Label(self.statusbar, textvariable=self.summary_text, font=self._font_small, padx=14)
        self.summary_lbl.pack(side="right")

    def _on_mousewheel(self, event):
        if event.delta:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _bind_keys(self):
        self.root.bind("<Control-k>", lambda e: self._focus_search())
        self.root.bind("<F5>", lambda e: self.scan_apps())
        self.root.bind("<Escape>", lambda e: self.query.set(""))
        self.root.bind("/", self._slash_focus)
        self.search_entry.bind("<Return>", lambda e: self.launch_first_match())

    def _slash_focus(self, event):
        if self.root.focus_get() != self.search_entry:
            self._focus_search()
            return "break"

    def _focus_search(self):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")

    def _tick_clock(self):
        self.clock_text.set(time.strftime("%H:%M:%S"))
        self.root.after(1000, self._tick_clock)

    def set_status(self, message):
        self.status_text.set(message)

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self._apply_theme()
        self._render_content()

    def toggle_lang(self):
        self.lang = "en" if self.lang == "ar" else "ar"
        self.snapshot = build_shell_snapshot(self.manager, self.lang)
        self._apply_theme()
        self._render_content()

    def select_tab(self, tab):
        self.tab = tab
        self._apply_theme()
        self._render_content()

    def _apply_theme(self):
        c = self._c
        self.root.configure(bg=c("bg"))
        self.topbar.configure(bg=c("panel"))
        self.brand_lbl.configure(text=f"◈ {self._t('brand')}", bg=c("panel"), fg=c("ink"))
        self.kernel_lbl.configure(text=self.snapshot["kernel"], bg=c("card"), fg=c("mute"))
        self.clock_lbl.configure(bg=c("panel"), fg=c("ink"))

        self.theme_btn.configure(bg=c("card"), fg=c("ink"), activebackground=c("card_hover"), activeforeground=c("ink"))
        self.lang_btn.configure(text=self._t("lang_btn"), bg=c("card"), fg=c("ink"),
                                activebackground=c("card_hover"), activeforeground=c("ink"))
        self.term_btn.configure(text=self._t("terminal"), bg=c("card"), fg=c("ink"),
                                activebackground=c("card_hover"), activeforeground=c("ink"))
        self.scan_btn.configure(text=self._t("scan"), bg=c("acc"), fg=c("acc_ink"),
                                activebackground=c("acc_hover"), activeforeground=c("acc_ink"))

        self.toolbar.configure(bg=c("bg"))
        self.tabs_frame.configure(bg=c("bg"))
        labels = {"all": self._t("tab_all"), "installed": self._t("tab_installed"), "interfaces": self._t("tab_interfaces")}
        for key, btn in self.tab_buttons.items():
            active = key == self.tab
            btn.configure(
                text=labels[key],
                bg=c("acc") if active else c("panel"),
                fg=c("acc_ink") if active else c("mute"),
                activebackground=c("acc_hover") if active else c("card_hover"),
                activeforeground=c("acc_ink") if active else c("ink"),
            )

        self.search_frame.configure(bg=c("input_bg"), highlightbackground=c("line"), highlightcolor=c("acc"))
        self.search_entry.configure(bg=c("input_bg"), fg=c("ink"), insertbackground=c("ink"))
        self.body_wrap.configure(bg=c("bg"))
        self.canvas.configure(bg=c("bg"))
        self.content.configure(bg=c("bg"))
        self.statusbar.configure(bg=c("panel"))
        self.status_lbl.configure(bg=c("panel"), fg=c("mute"))
        self.summary_lbl.configure(bg=c("panel"), fg=c("mute"))

    def _refresh_data(self):
        self.snapshot = build_shell_snapshot(self.manager, self.lang)
        installed_count = sum(1 for a in self.snapshot["apps"] if a["installed"])
        active_iface = next((i["name"] for i in self.snapshot["interfaces"] if i["active"]), self.snapshot["active_interface"])
        self.summary_text.set(self._t("summary").format(
            installed=installed_count,
            total=len(self.snapshot["apps"]),
            iface=active_iface,
        ))
        self.kernel_lbl.configure(text=self.snapshot["kernel"])
        self._render_content()

    def _render_content(self):
        for child in self.content.winfo_children():
            child.destroy()
        if self.tab == "interfaces":
            self._render_interfaces()
        else:
            self._render_apps()

    def _render_apps(self):
        tk = self.tk
        c = self._c
        items = filter_apps(self.snapshot["apps"], mode=self.tab, query=self.query.get())
        if not items:
            tk.Label(self.content, text=self._t("empty_apps"), bg=c("bg"), fg=c("mute"),
                     font=self._font_body, pady=40).pack(fill="x")
            return

        grid = tk.Frame(self.content, bg=c("bg"))
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="col")
        grid.columnconfigure(1, weight=1, uniform="col")

        for idx, app in enumerate(items):
            r, col = divmod(idx, 2)
            card = tk.Frame(grid, bg=c("card"), highlightbackground=c("line"), highlightthickness=1, padx=14, pady=12)
            card.grid(row=r, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 6 if col == 0 else 0), pady=(0, 10))

            top = tk.Frame(card, bg=c("card"))
            top.pack(fill="x")
            dot_color = c("ok") if app["installed"] else c("mute")
            tk.Label(top, text="●", bg=c("card"), fg=dot_color, font=self._font_body).pack(side="left", padx=(0, 6))
            tk.Label(top, text=app["name"], bg=c("card"), fg=c("ink"), font=self._font_card).pack(side="left")
            tk.Label(top, text=app["license"], bg=c("panel"), fg=c("mute"), font=self._font_small, padx=6, pady=1).pack(side="right")

            tk.Label(card, text=app["credit"], bg=c("card"), fg=c("mute"), font=self._font_small, anchor="w").pack(fill="x", pady=(2, 8))

            footer = tk.Frame(card, bg=c("card"))
            footer.pack(fill="x")
            state_txt = self._t("installed") if app["installed"] else self._t("not_installed")
            if app["source_downloaded"]:
                state_txt += " · " + self._t("source_ok")
            tk.Label(footer, text=state_txt, bg=c("card"), fg=c("ok") if app["installed"] else c("mute"),
                     font=self._font_small).pack(side="left")

            if app["installed"]:
                tk.Button(
                    footer, text=self._t("open"), bg=c("acc"), fg=c("acc_ink"),
                    activebackground=c("acc_hover"), activeforeground=c("acc_ink"),
                    relief="flat", bd=0, padx=14, pady=4, cursor="hand2", font=self._font_body,
                    command=lambda n=app["name"]: self.launch_app(n),
                ).pack(side="right")
            else:
                tk.Button(
                    footer, text=self._t("link"), bg=c("panel"), fg=c("ink"),
                    activebackground=c("card_hover"), activeforeground=c("ink"),
                    relief="flat", bd=0, padx=12, pady=4, cursor="hand2", font=self._font_body,
                    command=lambda n=app["name"]: self.link_app_dialog(n),
                ).pack(side="right")

    def _render_interfaces(self):
        tk = self.tk
        c = self._c
        grid = tk.Frame(self.content, bg=c("bg"))
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="icol")
        grid.columnconfigure(1, weight=1, uniform="icol")

        for idx, iface in enumerate(self.snapshot["interfaces"]):
            r, col = divmod(idx, 2)
            border = c("acc") if iface["active"] else c("line")
            card = tk.Frame(grid, bg=c("card"), highlightbackground=border, highlightthickness=1, padx=14, pady=12)
            card.grid(row=r, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 6 if col == 0 else 0), pady=(0, 10))

            top = tk.Frame(card, bg=c("card"))
            top.pack(fill="x")
            tk.Label(top, text=iface["name"], bg=c("card"), fg=c("ink"), font=self._font_card).pack(side="left")
            badge = self._t("active") if iface["active"] else (self._t("builtin") if iface["kind"] == "builtin" else iface["license"])
            badge_fg = c("acc_ink") if iface["active"] else c("mute")
            badge_bg = c("acc") if iface["active"] else c("panel")
            tk.Label(top, text=badge, bg=badge_bg, fg=badge_fg, font=self._font_small, padx=7, pady=1).pack(side="right")

            desc = iface["description_ar"] if self.lang == "ar" else iface["description_en"]
            tk.Label(card, text=desc, bg=c("card"), fg=c("mute"), font=self._font_small,
                     anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(4, 8))

            footer = tk.Frame(card, bg=c("card"))
            footer.pack(fill="x")
            if iface["available"]:
                avail_txt, avail_fg = self._t("available"), c("ok")
            elif not iface["supported_on_system"]:
                avail_txt, avail_fg = self._t("linux_only"), c("mute")
            else:
                avail_txt, avail_fg = self._t("unavailable"), c("warn")
            tk.Label(footer, text=avail_txt, bg=c("card"), fg=avail_fg, font=self._font_small).pack(side="left")

            if not iface["active"]:
                tk.Button(
                    footer, text=self._t("set_active"), bg=c("panel"), fg=c("ink"),
                    activebackground=c("card_hover"), activeforeground=c("ink"),
                    relief="flat", bd=0, padx=10, pady=4, cursor="hand2", font=self._font_small,
                    command=lambda i=iface["id"], n=iface["name"]: self.choose_interface(i, n),
                ).pack(side="right")

            if iface["installation"]["supported"]:
                cmd = " ".join(iface["installation"]["command"])
                tk.Label(card, text=f"{self._t('install_cmd')} sudo {cmd}", bg=c("card"), fg=c("mute"),
                         font=self._font_mono, anchor="w").pack(fill="x", pady=(6, 0))

    def scan_apps(self):
        if self.manager.scan_apps():
            self.set_status(self._t("status_scanned"))
        else:
            self.set_status(self.manager.last_error or "Scan failed.")
        self._refresh_data()

    def launch_app(self, name):
        if self.manager.launch_app(name):
            self.set_status(self._t("status_launched").format(name=name))
        else:
            self.set_status(self.manager.last_error or f"Failed to launch {name}.")
        self._refresh_data()

    def launch_first_match(self):
        if self.tab == "interfaces":
            return
        items = [a for a in filter_apps(self.snapshot["apps"], mode=self.tab, query=self.query.get()) if a["installed"]]
        if items:
            self.launch_app(items[0]["name"])
        else:
            self.set_status(self._t("status_no_match"))

    def link_app_dialog(self, name):
        if not self.filedialog:
            return
        filetypes = [("Executables", "*.exe")] if os.name == "nt" else [("All files", "*")]
        chosen = self.filedialog.askopenfilename(title=self._t("pick_title").format(name=name), filetypes=filetypes)
        if not chosen:
            return
        if self.manager.link_app(name, chosen):
            self.set_status(self._t("status_linked").format(name=name))
        else:
            self.set_status(self.manager.last_error or f"Failed to link {name}.")
        self._refresh_data()

    def choose_interface(self, interface_id, display_name):
        try:
            set_active_interface(interface_id, self.manager.cache_dir)
            self.set_status(self._t("status_iface").format(name=display_name))
        except (OSError, ValueError) as exc:
            self.set_status(str(exc))
        self._refresh_data()

    def open_terminal(self):
        command = open_terminal_command()
        if not command:
            self.set_status(self._t("status_no_term"))
            return
        try:
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, shell=False)
            self.set_status(f"Started {Path(command[0]).name}.")
        except OSError as exc:
            self.set_status(str(exc))
