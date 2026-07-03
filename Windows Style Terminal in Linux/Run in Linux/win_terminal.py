#!/usr/bin/env python3
"""
Windows-style Terminal for Linux
=================================
Lets you type familiar Windows/CMD commands and runs the equivalent
Linux command under the hood. Includes:
  - A big table of Windows -> Linux command translations
  - Smart handling for commands that need argument reshuffling
    (copy, move, del, ping, findstr, etc.)
  - A Tkinter GUI that looks/feels like a terminal window
  - A CLI fallback mode (--cli) if you just want the console version

Run:
    python3 win_terminal.py         # GUI mode (default)
    python3 win_terminal.py --cli   # plain terminal / console mode
"""

import os
import sys
import shlex
import subprocess
import threading
import platform
import shutil

# ---------------------------------------------------------------------------
# 1. SIMPLE 1-to-1 TRANSLATIONS
#    Windows command (lowercase) -> Linux command (no args needed, or args
#    can just be appended as-is at the end)
# ---------------------------------------------------------------------------
SIMPLE_TRANSLATIONS = {
    # File / directory listing
    "dir":        "ls -la",
    "tree":       "tree",
    # Screen / console
    "cls":        "clear",
    "color":      "echo 'Use tput setaf <color> on Linux, e.g. tput setaf 2'",
    "title":      "echo -ne '\\033]0;{args}\\007'",
    # Navigation / info
    "cd":         "cd",            # handled specially below
    "chdir":      "cd",            # handled specially below
    "pwd":        "pwd",
    "hostname":   "hostname",
    "whoami":     "whoami",
    "ver":        "uname -a",
    "vol":        "df -h",
    "systeminfo": "uname -a && lscpu && free -h && df -h",
    "driverquery":"lsmod",
    "path":       "echo $PATH",
    "set":        "env",
    "setx":       "export",
    # Date / time
    "date":       "date",
    "time":       "date +%T",
    # File ops
    "type":       "cat",
    "copy":       "cp",
    "xcopy":      "cp -r",
    "move":       "mv",
    "ren":        "mv",
    "rename":     "mv",
    "del":        "rm",
    "erase":      "rm",
    "md":         "mkdir",
    "mkdir":      "mkdir",
    "rd":         "rmdir",
    "rmdir":      "rmdir -r" if False else "rm -r",   # rd /s equivalent-ish
    "attrib":     "lsattr",
    "comp":       "cmp",
    "fc":         "diff",
    "more":       "less",
    "find":       "grep",
    "findstr":    "grep",
    "sort":       "sort",
    "clip":       "xclip -selection clipboard",
    # Networking
    "ipconfig":   "ip a",
    "ipconfig /all": "ip a",
    "ping":       "ping -c 4",
    "tracert":    "traceroute",
    "nslookup":   "nslookup",
    "netstat":    "netstat -tulnp",
    "arp":        "arp -a",
    "route":      "route -n",
    "net use":    "mount",
    "telnet":     "telnet",
    "ftp":        "ftp",
    "getmac":     "ip link show",
    "ssh":        "ssh",
    "scp":        "scp",
    "sftp":       "sftp",
    "mstsc":      "xfreerdp",
    "rdp":        "xfreerdp",
    # Processes
    "tasklist":   "ps aux",
    "taskkill":   "kill",
    "start":      "xdg-open",
    "shutdown":   "shutdown",
    "sc":         "systemctl",
    # Users / permissions
    "net user":   "cat /etc/passwd",
    "cacls":      "getfacl",
    "icacls":     "getfacl",
    "runas":      "sudo",
    # Disk
    "chkdsk":     "fsck",
    "format":     "mkfs",
    "diskpart":   "fdisk",
    "label":      "e2label",
    # Registry / system config (no direct equivalent - informational only)
    "reg":        "echo 'No direct equivalent - Linux uses config files, not a registry'",
    "gpupdate":   "echo 'No direct equivalent - Linux has no Group Policy'",
    "sfc":        "echo 'No direct equivalent - try: sudo apt --reinstall install <pkg>'",
    "powercfg":   "systemctl suspend  # example: powercfg /hibernate uses systemctl hibernate/suspend",
    # Compression
    "compact":    "gzip",
    "expand":     "gunzip",
    # Misc
    "help":       "man",
    "cls_alias":  "clear",
    "echo":       "echo",
    "pause":      "read -p 'Press Enter to continue...'",
    "exit":       "exit",
    "cmd":        "bash",
    "powershell": "bash",
    "assoc":      "xdg-mime query default",
    "where":      "which",
    "msg":        "wall",

    # --- Extra batch of Windows commands ---
    "mklink":     "ln -s",
    "mode":       "stty",
    "timeout":    "sleep",
    "quser":      "who",
    "logoff":     "loginctl terminate-session",
    "takeown":    "chown",
    "cipher":     "gpg",
    "subst":      "ln -s",
    "wevtutil":   "journalctl",
    "openfiles":  "lsof",
    "pathping":   "mtr",
    "nbtstat":    "smbstatus",
    "netsh":      "nmcli",
    "wmic":       "lscpu && lsblk && dmidecode",
    "chcp":       "locale",
    "doskey":     "history",
    "prompt":     "export PS1",
    "rem":        "#",
    "reset":      "reset",
    "verify":     "echo 'No direct equivalent - Linux writes to disk are checked via fsck'",
    "pushd":      "pushd",
    "popd":       "popd",
    "at":         "at",
    "schtasks":   "crontab -l",
    "msiexec":    "dpkg -i",
    "regsvr32":   "echo 'No direct equivalent - Linux uses shared libs (.so), registered via ldconfig'",
    "robocopy":   "rsync -avh",
    "lpq":        "lpq",
    "lpr":        "lpr",
    "print":      "lp",
    "call":       "source",
    "endlocal":   "echo 'No direct equivalent - use a subshell ( ) to scope variables instead'",
    "setlocal":   "echo 'No direct equivalent - use a subshell ( ) to scope variables instead'",
    "bcdedit":    "echo 'No direct equivalent - Linux boot config is managed via GRUB (/etc/default/grub)'",
    "gpresult":   "echo 'No direct equivalent - Linux has no Group Policy'",
    "convert":    "echo 'No direct equivalent - use tune2fs / resize2fs to change filesystem settings'",
    "diskcomp":   "cmp",
    "diskcopy":   "dd",
    "fsutil":     "df -h",
    "typeperf":   "sar",
    "logman":     "sar",
    "perfmon":    "top",
}

# ---------------------------------------------------------------------------
# 2. COMMANDS THAT NEED CUSTOM ARGUMENT HANDLING
#    Each function takes the list of args (everything after the command
#    name) and returns the full linux command string to run.
# ---------------------------------------------------------------------------
def _join(args):
    return " ".join(shlex.quote(a) for a in args)

def h_ping(args):
    return "ping -c 4 " + _join(args) if args else "ping -c 4 127.0.0.1"

def h_copy(args):
    return "cp " + _join(args)

def h_xcopy(args):
    return "cp -r " + _join(args)

def h_move(args):
    return "mv " + _join(args)

def h_ren(args):
    return "mv " + _join(args)

def h_del(args):
    return "rm " + _join(args)

def h_md(args):
    return "mkdir -p " + _join(args)

def h_rd(args):
    # emulate "rd /s /q" style recursive delete if a /s flag is present
    clean = [a for a in args if a.lower() not in ("/s", "/q")]
    return "rm -r " + _join(clean)

def h_type(args):
    return "cat " + _join(args)

def h_findstr(args):
    return "grep " + _join(args)

def h_find(args):
    return "grep " + _join(args)

def h_tasklist(args):
    return "ps aux"

def h_taskkill(args):
    # Windows: taskkill /PID 1234 /F   or   taskkill /IM notepad.exe /F
    pid = None
    image = None
    force = "/f" in [a.lower() for a in args]
    for i, a in enumerate(args):
        if a.lower() == "/pid" and i + 1 < len(args):
            pid = args[i + 1]
        if a.lower() == "/im" and i + 1 < len(args):
            image = args[i + 1]
    if pid:
        return f"kill {'-9 ' if force else ''}{pid}"
    if image:
        return f"pkill {'-9 ' if force else ''}-f {shlex.quote(image)}"
    return "kill " + _join(args)

def h_ipconfig(args):
    if args and args[0].lower() == "/all":
        return "ip a"
    if args and args[0].lower() in ("/release", "/renew"):
        return "sudo dhclient -r && sudo dhclient"
    if args and args[0].lower() == "/flushdns":
        return "sudo systemd-resolve --flush-caches || sudo resolvectl flush-caches"
    return "ip a"

def h_tracert(args):
    return "traceroute " + _join(args)

def h_netuse(args):
    return "mount " + _join(args)

def h_netuser(args):
    return "cat /etc/passwd"

def h_cls(args):
    return "clear"

def h_where(args):
    return "which " + _join(args)

def h_start(args):
    return "xdg-open " + _join(args)

def h_shutdown(args):
    lower = [a.lower() for a in args]
    if "/r" in lower:
        return "sudo reboot"
    if "/s" in lower:
        return "sudo shutdown now"
    if "/l" in lower:
        return "gnome-session-quit --logout --no-prompt"
    return "shutdown " + _join(args)

def h_more(args):
    return "less " + _join(args) if args else "less"

def h_attrib(args):
    return "lsattr " + _join(args) if args else "lsattr"

def h_fc(args):
    return "diff " + _join(args)

def h_comp(args):
    return "cmp " + _join(args)

def h_sc(args):
    return "systemctl " + _join(args)

def h_reg(args):
    return "echo 'Linux has no registry - edit config files in /etc or ~/.config instead'"

def h_title(args):
    text = " ".join(args)
    return f"echo -ne '\\033]0;{text}\\007'"

def h_pause(args):
    return "read -p 'Press Enter to continue...'"

def h_timeout(args):
    # Windows: timeout /t 10   ->  Linux: sleep 10
    secs = None
    for i, a in enumerate(args):
        if a.lower() == "/t" and i + 1 < len(args):
            secs = args[i + 1]
    if secs is None and args and args[0].isdigit():
        secs = args[0]
    return f"sleep {secs or 5}"

def h_mklink(args):
    # Windows: mklink link target   /  mklink /D link target (dir link)
    clean = [a for a in args if a.lower() not in ("/d", "/h", "/j")]
    return "ln -s " + _join(list(reversed(clean))) if len(clean) == 2 else "ln -s " + _join(clean)

def h_robocopy(args):
    return "rsync -avh " + _join(args)

def h_takeown(args):
    # takeown /F file.txt  ->  chown $USER file.txt
    clean = [a for a in args if a.lower() != "/f"]
    return "sudo chown $USER " + _join(clean)

def h_schtasks(args):
    return "crontab -l"

def h_quser(args):
    return "who"

def h_logoff(args):
    return "loginctl terminate-session $XDG_SESSION_ID"

def h_netsh(args):
    return "nmcli " + _join(args) if args else "nmcli"

# Map command name -> handler function
CUSTOM_HANDLERS = {
    "ping":       h_ping,
    "copy":       h_copy,
    "xcopy":      h_xcopy,
    "move":       h_move,
    "ren":        h_ren,
    "rename":     h_ren,
    "del":        h_del,
    "erase":      h_del,
    "md":         h_md,
    "mkdir":      h_md,
    "rd":         h_rd,
    "rmdir":      h_rd,
    "type":       h_type,
    "findstr":    h_findstr,
    "find":       h_find,
    "tasklist":   h_tasklist,
    "taskkill":   h_taskkill,
    "ipconfig":   h_ipconfig,
    "tracert":    h_tracert,
    "cls":        h_cls,
    "where":      h_where,
    "start":      h_start,
    "shutdown":   h_shutdown,
    "more":       h_more,
    "attrib":     h_attrib,
    "fc":         h_fc,
    "comp":       h_comp,
    "sc":         h_sc,
    "reg":        h_reg,
    "title":      h_title,
    "pause":      h_pause,
    "timeout":    h_timeout,
    "mklink":     h_mklink,
    "robocopy":   h_robocopy,
    "takeown":    h_takeown,
    "schtasks":   h_schtasks,
    "quser":      h_quser,
    "logoff":     h_logoff,
    "netsh":      h_netsh,
}

def h_net_start(args):
    return "sudo systemctl start " + _join(args)

def h_net_stop(args):
    return "sudo systemctl stop " + _join(args)

def h_net_share(args):
    return "smbstatus -S"

def h_net_time(args):
    return "timedatectl"

# Two-word Windows commands (e.g. "net user", "net use") need to be
# recognised before falling back to single-word lookups.
TWO_WORD_COMMANDS = {
    ("net", "use"):   h_netuse,
    ("net", "user"):  h_netuser,
    ("net", "start"): h_net_start,
    ("net", "stop"):  h_net_stop,
    ("net", "share"): h_net_share,
    ("net", "time"):  h_net_time,
}


def translate(cmd_line):
    """
    Turn a Windows-style command line into a Linux command line.
    Returns (linux_cmd, note) where note is an optional info string.
    """
    parts = shlex.split(cmd_line, posix=True)
    if not parts:
        return "", None

    # Check two-word commands first, e.g. "net user"
    if len(parts) >= 2:
        key = (parts[0].lower(), parts[1].lower())
        if key in TWO_WORD_COMMANDS:
            return TWO_WORD_COMMANDS[key](parts[2:]), None

    base = parts[0].lower()
    args = parts[1:]

    if base in CUSTOM_HANDLERS:
        return CUSTOM_HANDLERS[base](args), None

    if base in SIMPLE_TRANSLATIONS:
        linux_base = SIMPLE_TRANSLATIONS[base]
        if args:
            return f"{linux_base} {_join(args)}", None
        return linux_base, None

    # Unknown command - pass through unchanged (might already be a
    # valid Linux command, e.g. the user just typed "ls" or "grep")
    return cmd_line, "Not a recognised Windows command - running as-is"


# ---------------------------------------------------------------------------
# 2b. CLIENT / BINARY AVAILABILITY CHECKS
#    Some translations rely on separate client programs that aren't
#    installed on every Linux system by default (telnet, ssh clients,
#    RDP clients, etc). We check for these and give an install hint
#    instead of letting the command fail with a cryptic error.
# ---------------------------------------------------------------------------
INSTALL_HINTS = {
    "telnet":    "sudo apt install telnet",
    "ftp":       "sudo apt install ftp",
    "ssh":       "sudo apt install openssh-client",
    "scp":       "sudo apt install openssh-client",
    "sftp":      "sudo apt install openssh-client",
    "xfreerdp":  "sudo apt install freerdp2-x11   (or freerdp3-x11 on newer distros)",
    "traceroute":"sudo apt install traceroute",
    "mtr":       "sudo apt install mtr-tiny",
    "nmap":      "sudo apt install nmap",
    "nmcli":     "sudo apt install network-manager",
    "smbstatus": "sudo apt install samba-common-bin",
    "xclip":     "sudo apt install xclip",
    "tree":      "sudo apt install tree",
    "lsof":      "sudo apt install lsof",
    "dmidecode": "sudo apt install dmidecode",
    "rsync":     "sudo apt install rsync",
    "xdg-open":  "sudo apt install xdg-utils",
    "xdg-mime":  "sudo apt install xdg-utils",
    "at":        "sudo apt install at",
    "gpg":       "sudo apt install gnupg",
    "sar":       "sudo apt install sysstat",
    "lpq":       "sudo apt install cups-client",
    "lpr":       "sudo apt install cups-client",
    "lp":        "sudo apt install cups-client",
}

def check_binary_available(linux_cmd):
    """
    Look at the first word of the linux command (or the first word after
    'sudo') and check whether it exists on PATH. Returns a warning string
    if it's missing and we know how to install it, otherwise None.
    """
    try:
        first = shlex.split(linux_cmd)[0]
    except (ValueError, IndexError):
        return None
    if first == "sudo":
        try:
            first = shlex.split(linux_cmd)[1]
        except IndexError:
            return None
    if first in INSTALL_HINTS and shutil.which(first) is None:
        return f"'{first}' isn't installed. Install it with: {INSTALL_HINTS[first]}"
    return None


# ---------------------------------------------------------------------------
# 3. CORE EXECUTION
# ---------------------------------------------------------------------------
def run_command(cmd_line, output_callback):
    """
    Handles one command line: translates it, deals with 'cd' specially
    (since it must change the parent process's directory, not a
    subprocess's), and runs everything else via subprocess.
    output_callback(text) is called with any text that should be shown.
    """
    stripped = cmd_line.strip()
    if not stripped:
        return

    lower = stripped.lower()

    if lower in ("exit", "quit"):
        return "EXIT"

    # cd / chdir needs special handling: changing directory only makes
    # sense if we do it in *this* Python process, not a subprocess.
    if lower.startswith("cd") and (lower == "cd" or lower.startswith("cd ") or lower.startswith("chdir")):
        target = stripped.split(None, 1)[1].strip() if len(stripped.split(None, 1)) > 1 else ""
        target = target.strip('"')
        if not target:
            output_callback(os.getcwd() + "\n")
            return
        try:
            os.chdir(os.path.expanduser(target))
        except Exception as e:
            output_callback(f"Error: {e}\n")
        return

    linux_cmd, note = translate(stripped)
    if note:
        output_callback(f"[{note}]\n")

    warning = check_binary_available(linux_cmd)
    if warning:
        output_callback(f"[Warning] {warning}\n")

    output_callback(f"$ {linux_cmd}\n")

    try:
        result = subprocess.run(
            linux_cmd,
            shell=True,
            cwd=os.getcwd(),
            capture_output=True,
            text=True,
        )
        if result.stdout:
            output_callback(result.stdout)
        if result.stderr:
            output_callback(result.stderr)
    except Exception as e:
        output_callback(f"Error running command: {e}\n")


# ---------------------------------------------------------------------------
# 4. CLI MODE
# ---------------------------------------------------------------------------
def run_cli():
    print("=" * 60)
    print(" Windows-style Terminal for Linux  (CLI mode)")
    print(" Type 'exit' to quit, 'help' to list all commands, 'help <word>' to search")
    print("=" * 60)
    while True:
        try:
            prompt = f"{os.getcwd()}> "
            cmd = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        stripped_cmd = cmd.strip()
        if stripped_cmd.lower() == "help":
            list_supported_commands(print)
            continue
        if stripped_cmd.lower().startswith("help "):
            query = stripped_cmd[5:].strip()
            list_supported_commands(print, query=query)
            continue

        result = run_command(cmd, lambda t: print(t, end=""))
        if result == "EXIT":
            break


def list_supported_commands(printer, query=None):
    """Print every supported command and its Linux equivalent.
    If `query` is given, only commands containing that substring are shown."""
    names = sorted(set(list(SIMPLE_TRANSLATIONS.keys()) +
                        list(CUSTOM_HANDLERS.keys()) +
                        [" ".join(pair) for pair in TWO_WORD_COMMANDS]))
    if query:
        names = [n for n in names if query.lower() in n.lower()]

    printer(f"\nSupported Windows commands -> Linux equivalents ({len(names)}):\n")
    if not names:
        printer("  No matching commands.\n\n")
        return
    col_width = max(len(n) for n in names) + 2
    for n in names:
        if " " in n or n in CUSTOM_HANDLERS:
            eq = "(context-dependent, see examples)"
        else:
            eq = SIMPLE_TRANSLATIONS.get(n, "?")
        printer(f"  {n.ljust(col_width)} -> {eq}\n")
    printer("\n")


# ---------------------------------------------------------------------------
# 5. GUI MODE (Tkinter)
# ---------------------------------------------------------------------------
def run_gui():
    import tkinter as tk
    from tkinter import scrolledtext, font

    class TerminalGUI:
        def __init__(self, root):
            self.root = root
            root.title("Windows Terminal for Linux")
            root.geometry("900x560")
            root.configure(bg="#0c0c0c")

            mono = font.Font(family="Consolas", size=11)
            if mono.actual("family") != "Consolas":
                mono = font.Font(family="Courier New", size=11)
            self.mono = mono

            # Top toolbar with a button to browse all supported commands
            toolbar = tk.Frame(root, bg="#1e1e1e")
            toolbar.pack(fill="x", side="top")
            tk.Label(
                toolbar, text="Windows Terminal for Linux", fg="#4ec9b0",
                bg="#1e1e1e", font=("Segoe UI", 10, "bold")
            ).pack(side="left", padx=8, pady=4)
            tk.Button(
                toolbar, text="📋 Show All Commands", command=self.open_command_browser,
                bg="#2d2d2d", fg="#e0e0e0", activebackground="#3d3d3d",
                activeforeground="#ffffff", borderwidth=0, padx=10, pady=3,
                cursor="hand2",
            ).pack(side="right", padx=8, pady=4)

            # Output area (looks like a console)
            self.output = scrolledtext.ScrolledText(
                root,
                bg="#0c0c0c",
                fg="#e0e0e0",
                insertbackground="#e0e0e0",
                font=mono,
                wrap="word",
                borderwidth=0,
                highlightthickness=0,
            )
            self.output.pack(fill="both", expand=True, padx=6, pady=(6, 0))
            self.output.configure(state="disabled")

            self.output.tag_config("prompt", foreground="#4ec9b0")
            self.output.tag_config("cmd", foreground="#9cdcfe")
            self.output.tag_config("err", foreground="#f14c4c")
            self.output.tag_config("note", foreground="#dcdcaa")

            # Input row (prompt label + entry, like a real terminal line)
            input_frame = tk.Frame(root, bg="#0c0c0c")
            input_frame.pack(fill="x", padx=6, pady=6)

            self.prompt_label = tk.Label(
                input_frame, text=self._prompt_text(), fg="#4ec9b0",
                bg="#0c0c0c", font=mono
            )
            self.prompt_label.pack(side="left")

            self.entry = tk.Entry(
                input_frame, bg="#0c0c0c", fg="#e0e0e0",
                insertbackground="#e0e0e0", font=mono,
                borderwidth=0, highlightthickness=1,
                highlightcolor="#4ec9b0", highlightbackground="#333333",
            )
            self.entry.pack(side="left", fill="x", expand=True, ipady=3, padx=(4, 0))
            self.entry.focus_set()
            self.entry.bind("<Return>", self.on_enter)
            self.entry.bind("<Up>", self.history_up)
            self.entry.bind("<Down>", self.history_down)

            self.history = []
            self.hist_index = -1

            self.write(
                "Windows Terminal for Linux (GUI)\n"
                "Type Windows commands (dir, ipconfig, copy, del, ping, ...)\n"
                "Click '📋 Show All Commands' above (or type 'help') to browse "
                "every supported command. Type 'exit' to quit.\n\n"
            )

        def _prompt_text(self):
            return f"{os.getcwd()}> "

        def open_command_browser(self, prefill=""):
            names = sorted(set(list(SIMPLE_TRANSLATIONS.keys()) +
                                list(CUSTOM_HANDLERS.keys()) +
                                [" ".join(pair) for pair in TWO_WORD_COMMANDS]))

            win = tk.Toplevel(self.root)
            win.title("All Supported Commands")
            win.geometry("560x520")
            win.configure(bg="#0c0c0c")

            search_frame = tk.Frame(win, bg="#0c0c0c")
            search_frame.pack(fill="x", padx=8, pady=8)
            tk.Label(search_frame, text="Search:", bg="#0c0c0c", fg="#e0e0e0").pack(side="left")
            search_var = tk.StringVar()
            search_entry = tk.Entry(
                search_frame, textvariable=search_var, bg="#1e1e1e", fg="#e0e0e0",
                insertbackground="#e0e0e0", font=self.mono, borderwidth=0,
                highlightthickness=1, highlightcolor="#4ec9b0",
                highlightbackground="#333333",
            )
            search_entry.pack(side="left", fill="x", expand=True, ipady=3, padx=(6, 0))
            if prefill:
                search_var.set(prefill)
            search_entry.focus_set()
            search_entry.icursor("end")

            list_area = scrolledtext.ScrolledText(
                win, bg="#0c0c0c", fg="#e0e0e0", font=self.mono,
                wrap="none", borderwidth=0, highlightthickness=0,
            )
            list_area.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            list_area.tag_config("cmdname", foreground="#9cdcfe")

            def get_equivalent(name):
                if " " in name:
                    return "(context-dependent, see examples)"
                if name in CUSTOM_HANDLERS:
                    return "(context-dependent, see examples)"
                return SIMPLE_TRANSLATIONS.get(name, "?")

            def refresh(*_):
                query = search_var.get().strip().lower()
                list_area.configure(state="normal")
                list_area.delete("1.0", "end")
                shown = [n for n in names if query in n.lower()] if query else names
                if not shown:
                    list_area.insert("end", "No matching commands.\n")
                col_width = max((len(n) for n in shown), default=10) + 2
                for n in shown:
                    list_area.insert("end", n.ljust(col_width), "cmdname")
                    list_area.insert("end", f"-> {get_equivalent(n)}\n")
                list_area.configure(state="disabled")

            search_var.trace_add("write", refresh)
            refresh()

            tk.Label(
                win, text=f"{len(names)} commands supported - type to filter",
                bg="#0c0c0c", fg="#7a7a7a", font=("Segoe UI", 8)
            ).pack(pady=(0, 6))

        def write(self, text, tag=None):
            self.output.configure(state="normal")
            if tag:
                self.output.insert("end", text, tag)
            else:
                self.output.insert("end", text)
            self.output.see("end")
            self.output.configure(state="disabled")

        def on_enter(self, event):
            cmd = self.entry.get()
            self.entry.delete(0, "end")
            if cmd.strip():
                self.history.append(cmd)
            self.hist_index = len(self.history)

            self.write(self._prompt_text(), "prompt")
            self.write(cmd + "\n", "cmd")

            lower_cmd = cmd.strip().lower()
            if lower_cmd == "help" or lower_cmd == "commands":
                self.open_command_browser()
                self.update_prompt()
                return
            if lower_cmd.startswith("help "):
                self.open_command_browser(prefill=cmd.strip()[5:].strip())
                self.update_prompt()
                return

            if lower_cmd in ("exit", "quit"):
                self.root.after(200, self.root.destroy)
                return

            # Run in a background thread so the GUI doesn't freeze on
            # long-running commands (ping, etc.)
            threading.Thread(target=self._execute, args=(cmd,), daemon=True).start()

        def _execute(self, cmd):
            def cb(text):
                tag = "err" if text.startswith("[Warning]") else None
                self.root.after(0, lambda: self.write(text, tag))
            result = run_command(cmd, cb)
            self.root.after(0, self.update_prompt)
            if result == "EXIT":
                self.root.after(200, self.root.destroy)

        def update_prompt(self):
            self.prompt_label.config(text=self._prompt_text())

        def history_up(self, event):
            if self.history and self.hist_index > 0:
                self.hist_index -= 1
                self.entry.delete(0, "end")
                self.entry.insert(0, self.history[self.hist_index])

        def history_down(self, event):
            if self.history and self.hist_index < len(self.history) - 1:
                self.hist_index += 1
                self.entry.delete(0, "end")
                self.entry.insert(0, self.history[self.hist_index])
            else:
                self.hist_index = len(self.history)
                self.entry.delete(0, "end")

    root = tk.Tk()
    TerminalGUI(root)
    root.mainloop()


# ---------------------------------------------------------------------------
# 6. ENTRY POINT
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if platform.system() == "Windows":
        print("This tool translates Windows commands TO Linux commands - "
              "run it on a Linux machine.")
        sys.exit(1)

    if "--cli" in sys.argv:
        run_cli()
    else:
        try:
            run_gui()
        except ImportError:
            print("Tkinter not available (try: sudo apt install python3-tk). "
                  "Falling back to CLI mode.\n")
            run_cli()
