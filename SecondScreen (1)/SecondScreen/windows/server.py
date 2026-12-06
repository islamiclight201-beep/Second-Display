import ctypes, io, os, queue, shutil, socket, struct, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, messagebox
import mss, pyautogui
from PIL import Image

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(i[4][0])
    except Exception:
        pass
    return sorted(ips)


def find_adb():
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    for p in (os.path.join(base, "adb.exe"), os.path.join(base, "platform-tools", "adb.exe")):
        if os.path.exists(p):
            return p
    return shutil.which("adb")


def run_adb(*args):
    exe = find_adb()
    if not exe:
        raise RuntimeError("adb.exe not found. Download Android 'platform-tools' and put adb.exe "
                           "(with its 2 DLLs) next to this program, or add it to PATH.")
    r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=20,
                       creationflags=0x08000000 if os.name == "nt" else 0)
    return (r.stdout or "") + (r.stderr or "")


def usb_setup(port):
    try:
        out = run_adb("devices")
        devs = [l for l in out.splitlines()[1:] if l.strip().endswith("device")]
        if not devs:
            if "unauthorized" in out:
                return False, "Phone found but not authorized. Unlock the phone and tap 'Allow USB debugging'."
            return False, ("No phone found over USB.\n1) Plug in the cable (data cable, not charge-only)\n"
                           "2) Phone: Settings > About phone > tap Build number 7 times\n"
                           "3) Settings > Developer options > turn on USB debugging")
        run_adb("reverse", f"tcp:{port}", f"tcp:{port}")
        return True, "USB ready"
    except Exception as ex:
        return False, str(ex)


def usb_remove(port):
    try:
        run_adb("reverse", "--remove", f"tcp:{port}")
    except Exception:
        pass


class Streamer:
    def __init__(self, port, mon_index, fps, quality, touch, log, max_w=1920):
        self.max_w = max_w
        self.port, self.mon_index, self.fps = port, mon_index, fps
        self.quality, self.touch, self.log = quality, touch, log
        self.running = False
        self.srv = None
        self.client = None

    def start(self):
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("0.0.0.0", self.port))
        self.srv.listen(1)
        self.running = True
        threading.Thread(target=self._accept, daemon=True).start()

    def stop(self):
        self.running = False
        for s in (self.client, self.srv):
            try:
                s.close()
            except Exception:
                pass

    def _accept(self):
        while self.running:
            try:
                conn, addr = self.srv.accept()
            except Exception:
                break
            if self.client:
                try:
                    self.client.close()
                except Exception:
                    pass
            self.client = conn
            threading.Thread(target=self._handle, args=(conn, addr), daemon=True).start()

    def _handle(self, conn, addr):
        self.log(f"Phone connected: {addr[0]}")
        stop = threading.Event()
        try:
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            f = conn.makefile("rb")
            parts = f.readline().decode().split()
            w, h = int(parts[1]), int(parts[2])
            with mss.mss() as sct:
                if self.mon_index >= len(sct.monitors):
                    self.mon_index = 1
                mon = sct.monitors[self.mon_index]

                def reader():
                    try:
                        for line in f:
                            if not self.touch:
                                continue
                            p = line.decode().split()
                            if len(p) < 3:
                                continue
                            x = mon["left"] + int(float(p[1]) * mon["width"])
                            y = mon["top"] + int(float(p[2]) * mon["height"])
                            pyautogui.moveTo(x, y)
                            if p[0] == "D":
                                pyautogui.mouseDown()
                            elif p[0] == "U":
                                pyautogui.mouseUp()
                    except Exception:
                        pass
                    stop.set()

                threading.Thread(target=reader, daemon=True).start()
                interval = 1.0 / self.fps
                while self.running and not stop.is_set():
                    t0 = time.time()
                    shot = sct.grab(mon)
                    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                    sc = min(w / img.width, h / img.height, self.max_w / img.width, 1.0)
                    if sc < 1.0:
                        img = img.resize((int(img.width * sc), int(img.height * sc)), Image.BILINEAR)
                    buf = io.BytesIO()
                    img.save(buf, "JPEG", quality=self.quality, subsampling=2)
                    data = buf.getvalue()
                    conn.sendall(struct.pack(">I", len(data)) + data)
                    time.sleep(max(0, interval - (time.time() - t0)))
        except Exception as e:
            self.log(f"Connection ended ({e})")
        finally:
            try:
                conn.close()
            except Exception:
                pass
            self.log("Phone disconnected - waiting for connection...")


class App:
    def __init__(self, root):
        self.root = root
        root.title("Phone Second Screen - PC")
        root.resizable(False, False)
        self.q = queue.Queue()
        self.streamer = None
        self.usb_port = None
        pad = {"padx": 8, "pady": 4}

        self.mode = tk.StringVar(value="wifi")
        mf = ttk.LabelFrame(root, text="Connection type")
        mf.grid(row=0, column=0, columnspan=2, sticky="ew", **pad)
        ttk.Radiobutton(mf, text="Wi-Fi (IP address)", variable=self.mode, value="wifi", command=self.mode_changed).pack(side="left", padx=10, pady=4)
        ttk.Radiobutton(mf, text="USB cable", variable=self.mode, value="usb", command=self.mode_changed).pack(side="left", padx=10)

        ttk.Label(root, text="Your PC IP:").grid(row=1, column=0, sticky="w", **pad)
        ips = local_ips()
        self.ip = ttk.Combobox(root, values=ips, state="readonly", width=20)
        if ips:
            self.ip.current(0)
        self.ip.grid(row=1, column=1, **pad)

        ttk.Label(root, text="Port:").grid(row=2, column=0, sticky="w", **pad)
        self.port = ttk.Entry(root, width=22)
        self.port.insert(0, "5555")
        self.port.grid(row=2, column=1, **pad)

        ttk.Label(root, text="Monitor to send:").grid(row=3, column=0, sticky="w", **pad)
        self.mon = ttk.Combobox(root, state="readonly", width=20)
        self.mon.grid(row=3, column=1, **pad)
        ttk.Button(root, text="Refresh monitors", command=self.refresh).grid(row=4, column=0, **pad)
        ttk.Button(root, text="Open Display Settings",
                   command=lambda: os.startfile("ms-settings:display")).grid(row=4, column=1, **pad)

        ttk.Label(root, text="Quality (30-90):").grid(row=5, column=0, sticky="w", **pad)
        self.quality = ttk.Spinbox(root, from_=30, to=90, width=20); self.quality.set(60)
        self.quality.grid(row=5, column=1, **pad)

        ttk.Label(root, text="Frame rate (10-60):").grid(row=6, column=0, sticky="w", **pad)
        self.fps = ttk.Spinbox(root, from_=10, to=60, width=20); self.fps.set(30)
        self.fps.grid(row=6, column=1, **pad)

        ttk.Label(root, text="Max width (px):").grid(row=7, column=0, sticky="w", **pad)
        self.maxw = ttk.Combobox(root, values=["1280", "1600", "1920", "2560"], width=20)
        self.maxw.set("1920")
        self.maxw.grid(row=7, column=1, **pad)

        self.touch = tk.BooleanVar(value=True)
        ttk.Checkbutton(root, text="Allow touch control from phone", variable=self.touch).grid(row=8, column=0, columnspan=2, **pad)

        self.hint = ttk.Label(root, text="", foreground="#06a", wraplength=330)
        self.hint.grid(row=9, column=0, columnspan=2, **pad)
        self.note = ttk.Label(root, text="", foreground="#a60", wraplength=330)
        self.note.grid(row=10, column=0, columnspan=2, **pad)

        self.btn = ttk.Button(root, text="Start / Connect", command=self.toggle)
        self.btn.grid(row=11, column=0, columnspan=2, pady=8)
        self.status = ttk.Label(root, text="Stopped", foreground="gray")
        self.status.grid(row=12, column=0, columnspan=2, **pad)
        self.refresh()
        self.mode_changed()
        self.poll()

    def mode_changed(self):
        if self.mode.get() == "usb":
            self.hint.config(text="USB: plug in the phone (USB debugging ON), click Start, then on the phone tap 'Connect via USB'.")
            self.ip.config(state="disabled")
        else:
            self.hint.config(text="Wi-Fi: phone and PC on the same network. Type the IP and port above into the phone app, tap Connect.")
            self.ip.config(state="readonly")

    def refresh(self):
        with mss.mss() as sct:
            mons = [f"Monitor {i} ({m['width']}x{m['height']})" for i, m in enumerate(sct.monitors) if i > 0]
        self.mon["values"] = mons
        self.mon.current(len(mons) - 1)
        if len(mons) == 1:
            self.note.config(text="Only 1 monitor found: the phone will MIRROR your screen. For a true "
                                  "second display, install a virtual display driver, click Refresh, then pick the new monitor.")
        else:
            self.note.config(text="Extra monitor found. In Display Settings choose 'Extend these displays'.")

    def log(self, msg):
        self.q.put(msg)

    def poll(self):
        while not self.q.empty():
            self.status.config(text=self.q.get(), foreground="black")
        self.root.after(200, self.poll)

    def toggle(self):
        if self.streamer:
            self.streamer.stop()
            self.streamer = None
            if self.usb_port:
                usb_remove(self.usb_port)
                self.usb_port = None
            self.btn.config(text="Start / Connect")
            self.status.config(text="Stopped", foreground="gray")
            return
        try:
            port = int(self.port.get())
            if self.mode.get() == "usb":
                ok, msg = usb_setup(port)
                if not ok:
                    messagebox.showerror("USB connection", msg)
                    return
                self.usb_port = port
            s = Streamer(port, self.mon.current() + 1, int(self.fps.get()),
                         int(self.quality.get()), self.touch.get(), self.log, int(self.maxw.get()))
            s.start()
        except Exception as ex:
            messagebox.showerror("Error", f"Could not start: {ex}")
            return
        self.streamer = s
        self.btn.config(text="Stop")
        if self.mode.get() == "usb":
            self.log("USB ready - tap 'Connect via USB' on the phone")
        else:
            self.log(f"Waiting for phone on {self.ip.get()}:{port} ...")


if __name__ == "__main__":
    r = tk.Tk()
    App(r)
    r.mainloop()
