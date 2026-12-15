import ctypes
import threading
import time
import tkinter as tk
from pynput.keyboard import Key, Listener as KeyboardListener
from pynput.mouse import Button, Listener as MouseListener

# --- Windows Click-Through & Transparency Setup ---
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020


def make_window_clickthrough(hwnd):
    try:
        styles = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(
            hwnd, GWL_EXSTYLE, styles | WS_EX_LAYERED | WS_EX_TRANSPARENT
        )
    except Exception:
        pass


class SmoothSlider(tk.Canvas):

    def __init__(
        self,
        parent,
        min_val,
        max_val,
        initial_val,
        command=None,
        bg="#18181b",
        trough_color="#3f3f46",
        fill_color="#3b82f6",
        thumb_color="#e4e4e7",
        height=18,
    ):
        super().__init__(
            parent, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.min_val = min_val
        self.max_val = max_val
        self.val = max(min_val, min(max_val, initial_val))
        self.command = command
        self.trough_color = trough_color
        self.fill_color = fill_color
        self.thumb_color = thumb_color
        self.pad = 7

        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self.on_drag)
        self.bind("<B1-Motion>", self.on_drag)

    def set(self, val):
        self.val = max(self.min_val, min(self.max_val, int(val)))
        self.draw()

    def on_drag(self, event):
        w = self.winfo_width()
        usable = max(1, w - 2 * self.pad)
        ratio = (event.x - self.pad) / usable
        ratio = max(0.0, min(1.0, ratio))
        new_val = int(round(self.min_val + ratio * (self.max_val - self.min_val)))
        if new_val != self.val:
            self.val = new_val
            self.draw()
            if self.command:
                self.command(self.val)

    def draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            return
        cy = h // 2
        x0 = self.pad
        x1 = w - self.pad
        usable = max(1, x1 - x0)

        ratio = (self.val - self.min_val) / max(1, (self.max_val - self.min_val))
        thumb_x = x0 + ratio * usable

        self.create_line(
            x0, cy, x1, cy, fill=self.trough_color, width=4, capstyle="round"
        )
        if thumb_x > x0:
            self.create_line(
                x0, cy, thumb_x, cy, fill=self.fill_color, width=4, capstyle="round"
            )
        r = 6
        self.create_oval(
            thumb_x - r,
            cy - r,
            thumb_x + r,
            cy + r,
            fill=self.thumb_color,
            outline="",
        )


class MichaelsCrosshairHUD:

    def __init__(self):
        self.running = True
        self.visible = True
        self.recoil_enabled = True
        self.automatic_mode = False
        self.holding_left = False
        self.recoil_offset = 0.0

        # Crosshair Settings
        self.styles = ["Cross", "Dot", "Circle", "T-Shape"]
        self.style_idx = 0
        self.colors = [
            ("Green", "#22c55e"),
            ("Cyan", "#06b6d4"),
            ("Red", "#ef4444"),
            ("Yellow", "#eab308"),
            ("White", "#ffffff"),
        ]
        self.color_idx = 0

        self.size = 12
        self.thickness = 2
        self.gap = 4

        # Hotkeys
        self.toggle_key = Key.f7
        self.close_key = None
        self.waiting_for_key = None

        # --- Build Control HUD Window ---
        self.root = tk.Tk()
        self.root.title("Michael's Crosshair")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.90)
        self.root.configure(bg="#18181b")
        self.root.geometry("265x425+30+30")

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()

        # Make window draggable
        self.root.bind("<ButtonPress-1>", self.start_move)
        self.root.bind("<B1-Motion>", self.do_move)

        # --- Header / Drag Bar ---
        top_bar = tk.Frame(self.root, bg="#27272a", height=24)
        top_bar.pack(fill="x")
        top_bar.bind("<ButtonPress-1>", self.start_move)
        top_bar.bind("<B1-Motion>", self.do_move)

        title_lbl = tk.Label(
            top_bar,
            text=" ⚡ Michael's Crosshair",
            fg="#a1a1aa",
            bg="#27272a",
            font=("Segoe UI", 8, "bold"),
        )
        title_lbl.pack(side="left", padx=4)
        title_lbl.bind("<ButtonPress-1>", self.start_move)
        title_lbl.bind("<B1-Motion>", self.do_move)

        close_btn = tk.Button(
            top_bar,
            text="✕",
            command=self.quit_app,
            bg="#27272a",
            fg="#ef4444",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            activebackground="#3f3f46",
            cursor="hand2",
        )
        close_btn.pack(side="right", padx=6)

        # --- Status Display ---
        self.status_lbl = tk.Label(
            self.root,
            text="CROSSHAIR: ON",
            fg="#22c55e",
            bg="#18181b",
            font=("Segoe UI", 12, "bold"),
        )
        self.status_lbl.pack(pady=(8, 4))

        # --- Style & Color Selector Row ---
        selector_frame = tk.Frame(self.root, bg="#18181b")
        selector_frame.pack(fill="x", padx=12, pady=(2, 6))

        self.style_btn = tk.Button(
            selector_frame,
            text="Style: Cross",
            command=self.cycle_style,
            bg="#27272a",
            fg="#e4e4e7",
            bd=0,
            padx=8,
            pady=4,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.style_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))

        self.color_btn = tk.Button(
            selector_frame,
            text="Color: Green",
            command=self.cycle_color,
            bg="#27272a",
            fg="#22c55e",
            bd=0,
            padx=8,
            pady=4,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.color_btn.pack(side="right", fill="x", expand=True, padx=(3, 0))

        # --- Sliders ---
        self.size_var, self.size_entry, self.size_slider = self._build_slider_row(
            "Size:", "PX", 2, 60, self.size, self.on_size_slider, self.on_size_commit
        )
        self.thick_var, self.thick_entry, self.thick_slider = self._build_slider_row(
            "Thickness:", "PX", 1, 12, self.thickness, self.on_thick_slider, self.on_thick_commit
        )
        self.gap_var, self.gap_entry, self.gap_slider = self._build_slider_row(
            "Gap:", "PX", 0, 30, self.gap, self.on_gap_slider, self.on_gap_commit
        )

        # --- Dynamic Recoil & Reset Row ---
        extra_frame = tk.Frame(self.root, bg="#18181b")
        extra_frame.pack(fill="x", padx=12, pady=(4, 4))

        self.recoil_btn = tk.Button(
            extra_frame,
            text="Recoil Bloom: ON",
            command=self.toggle_recoil,
            bg="#27272a",
            fg="#22c55e",
            bd=0,
            padx=8,
            pady=4,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.recoil_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))

        reset_btn = tk.Button(
            extra_frame,
            text="Reset Default",
            command=self.reset_defaults,
            bg="#27272a",
            fg="#a1a1aa",
            bd=0,
            padx=8,
            pady=4,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        reset_btn.pack(side="right", fill="x", expand=True, padx=(3, 0))

        # --- Automatic Hold-Expand Row ---
        auto_frame = tk.Frame(self.root, bg="#18181b")
        auto_frame.pack(fill="x", padx=12, pady=(0, 6))

        self.auto_btn = tk.Button(
            auto_frame,
            text="Automatic: OFF",
            command=self.toggle_automatic,
            bg="#27272a",
            fg="#ef4444",
            bd=0,
            padx=8,
            pady=4,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.auto_btn.pack(fill="x")

        # --- Row 1 Controls: Toggle Crosshair Key + Button ---
        row1 = tk.Frame(self.root, bg="#18181b")
        row1.pack(fill="x", padx=12, pady=(2, 4))

        self.toggle_key_btn = tk.Button(
            row1,
            text="Show Key: F7",
            command=lambda: self.bind_new_key("toggle"),
            bg="#27272a",
            fg="#e4e4e7",
            bd=0,
            padx=8,
            pady=3,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.toggle_key_btn.pack(side="left")

        self.toggle_vis_btn = tk.Button(
            row1,
            text="Toggle Show",
            command=self.toggle_visible,
            bg="#3b82f6",
            fg="white",
            bd=0,
            padx=10,
            pady=3,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.toggle_vis_btn.pack(side="right")

        # --- Row 2 Controls: Close App Hotkey + Button ---
        row2 = tk.Frame(self.root, bg="#18181b")
        row2.pack(fill="x", padx=12, pady=(2, 8))

        self.close_key_btn = tk.Button(
            row2,
            text="Close Key: NONE",
            command=lambda: self.bind_new_key("close"),
            bg="#27272a",
            fg="#e4e4e7",
            bd=0,
            padx=8,
            pady=3,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.close_key_btn.pack(side="left")

        self.close_app_btn = tk.Button(
            row2,
            text="Close App",
            command=self.quit_app,
            bg="#ef4444",
            fg="white",
            bd=0,
            padx=10,
            pady=3,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        self.close_app_btn.pack(side="right")

        # --- Build Transparent Click-Through Crosshair Overlay ---
        self.overlay = tk.Toplevel(self.root)
        self.overlay.overrideredirect(True)
        self.overlay.attributes("-topmost", True)
        self.overlay_size = 240
        cx = (self.screen_w - self.overlay_size) // 2
        cy = (self.screen_h - self.overlay_size) // 2
        self.overlay.geometry(f"{self.overlay_size}x{self.overlay_size}+{cx}+{cy}")

        # Transparent background key color (Windows)
        self.trans_bg = "#010101"
        self.overlay.configure(bg=self.trans_bg)
        self.overlay.attributes("-transparentcolor", self.trans_bg)

        self.canvas = tk.Canvas(
            self.overlay,
            width=self.overlay_size,
            height=self.overlay_size,
            bg=self.trans_bg,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

        # Apply Windows click-through style after window maps
        self.overlay.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(self.overlay.winfo_id())
        if hwnd == 0:
            hwnd = self.overlay.winfo_id()
        make_window_clickthrough(hwnd)

        # Listeners & Recoil Animation Loop
        self.k_listener = KeyboardListener(on_press=self.on_press)
        self.m_listener = MouseListener(on_click=self.on_click)
        self.k_listener.start()
        self.m_listener.start()

        self.draw_crosshair()
        self.animate_recoil()

    def _build_slider_row(
        self, label_text, unit_text, min_v, max_v, init_v, slider_cmd, commit_cmd
    ):
        frame = tk.Frame(self.root, bg="#18181b")
        frame.pack(fill="x", padx=12, pady=(2, 0))

        top = tk.Frame(frame, bg="#18181b")
        top.pack(fill="x")

        tk.Label(
            top, text=label_text, fg="#e4e4e7", bg="#18181b", font=("Segoe UI", 9)
        ).pack(side="left")

        var = tk.StringVar(value=str(init_v))
        entry = tk.Entry(
            top,
            textvariable=var,
            width=5,
            justify="center",
            bg="#27272a",
            fg="#e4e4e7",
            insertbackground="white",
            bd=0,
            font=("Segoe UI", 9, "bold"),
        )
        entry.pack(side="left", padx=(6, 4), ipady=1)
        entry.bind("<Return>", commit_cmd)
        entry.bind("<FocusOut>", commit_cmd)

        tk.Label(
            top, text=unit_text, fg="#a1a1aa", bg="#18181b", font=("Segoe UI", 9)
        ).pack(side="left")

        slider = SmoothSlider(
            frame, min_val=min_v, max_val=max_v, initial_val=init_v, command=slider_cmd
        )
        slider.pack(fill="x", pady=(2, 4))

        return var, entry, slider

    # --- Window Dragging ---
    def start_move(self, event):
        if event.widget not in (self.size_entry, self.thick_entry, self.gap_entry):
            self.root.focus_force()
        self._x = event.x
        self._y = event.y

    def do_move(self, event):
        x = self.root.winfo_x() + (event.x - self._x)
        y = self.root.winfo_y() + (event.y - self._y)
        self.root.geometry(f"+{x}+{y}")

    # --- Slider & Entry Callbacks ---
    def on_size_slider(self, val):
        self.size = int(val)
        self.size_var.set(str(self.size))
        self.draw_crosshair()

    def on_size_commit(self, event=None):
        try:
            self.size = max(1, min(100, int(self.size_var.get().strip())))
        except ValueError:
            pass
        self.size_var.set(str(self.size))
        self.size_slider.set(min(self.size, 60))
        self.draw_crosshair()
        if event and event.keysym == "Return":
            self.root.focus_force()

    def on_thick_slider(self, val):
        self.thickness = int(val)
        self.thick_var.set(str(self.thickness))
        self.draw_crosshair()

    def on_thick_commit(self, event=None):
        try:
            self.thickness = max(1, min(30, int(self.thick_var.get().strip())))
        except ValueError:
            pass
        self.thick_var.set(str(self.thickness))
        self.thick_slider.set(min(self.thickness, 12))
        self.draw_crosshair()
        if event and event.keysym == "Return":
            self.root.focus_force()

    def on_gap_slider(self, val):
        self.gap = int(val)
        self.gap_var.set(str(self.gap))
        self.draw_crosshair()

    def on_gap_commit(self, event=None):
        try:
            self.gap = max(0, min(80, int(self.gap_var.get().strip())))
        except ValueError:
            pass
        self.gap_var.set(str(self.gap))
        self.gap_slider.set(min(self.gap, 30))
        self.draw_crosshair()
        if event and event.keysym == "Return":
            self.root.focus_force()

    # --- Crosshair Customization ---
    def cycle_style(self):
        self.style_idx = (self.style_idx + 1) % len(self.styles)
        self.style_btn.config(text=f"Style: {self.styles[self.style_idx]}")
        self.draw_crosshair()

    def cycle_color(self):
        self.color_idx = (self.color_idx + 1) % len(self.colors)
        name, hex_c = self.colors[self.color_idx]
        self.color_btn.config(text=f"Color: {name}", fg=hex_c)
        self.draw_crosshair()

    def toggle_recoil(self):
        self.recoil_enabled = not self.recoil_enabled
        if self.recoil_enabled:
            self.recoil_btn.config(text="Recoil Bloom: ON", fg="#22c55e")
        else:
            self.recoil_btn.config(text="Recoil Bloom: OFF", fg="#ef4444")
            self.recoil_offset = 0.0
            self.draw_crosshair()

    def toggle_automatic(self):
        self.automatic_mode = not self.automatic_mode
        if self.automatic_mode:
            self.auto_btn.config(text="Automatic: ON", fg="#22c55e")
        else:
            self.auto_btn.config(text="Automatic: OFF", fg="#ef4444")

    def reset_defaults(self):
        self.style_idx = 0
        self.color_idx = 0
        self.size = 12
        self.thickness = 2
        self.gap = 4
        self.automatic_mode = False
        self.style_btn.config(text="Style: Cross")
        self.color_btn.config(text="Color: Green", fg="#22c55e")
        self.auto_btn.config(text="Automatic: OFF", fg="#ef4444")
        self.size_var.set("12")
        self.size_slider.set(12)
        self.thick_var.set("2")
        self.thick_slider.set(2)
        self.gap_var.set("4")
        self.gap_slider.set(4)
        self.draw_crosshair()

    def toggle_visible(self):
        self.visible = not self.visible
        if self.visible:
            self.overlay.deiconify()
            self.status_lbl.config(text="CROSSHAIR: ON", fg="#22c55e")
            self.draw_crosshair()
        else:
            self.overlay.withdraw()
            self.status_lbl.config(text="CROSSHAIR: OFF", fg="#ef4444")

    # --- Crosshair Rendering ---
    def draw_crosshair(self):
        self.canvas.delete("all")
        if not self.visible:
            return

        c = self.overlay_size // 2
        style = self.styles[self.style_idx]
        _, color = self.colors[self.color_idx]
        g = int(self.gap + self.recoil_offset)
        s = self.size
        t = self.thickness

        if style == "Dot":
            r = max(1, s // 2)
            self.canvas.create_oval(
                c - r, c - r, c + r, c + r, fill=color, outline="#000000", width=1
            )
        elif style == "Circle":
            r = max(2, s + int(self.recoil_offset))
            self.canvas.create_oval(
                c - r, c - r, c + r, c + r, outline=color, width=t
            )
            self.canvas.create_oval(c - 1, c - 1, c + 1, c + 1, fill=color, outline="")
        elif style == "Cross":
            self.canvas.create_line(c, c - g - s, c, c - g, fill=color, width=t)
            self.canvas.create_line(c, c + g, c, c + g + s, fill=color, width=t)
            self.canvas.create_line(c - g - s, c, c - g, c, fill=color, width=t)
            self.canvas.create_line(c + g, c, c + g + s, c, fill=color, width=t)
        elif style == "T-Shape":
            self.canvas.create_line(c, c + g, c, c + g + s, fill=color, width=t)
            self.canvas.create_line(c - g - s, c, c - g, c, fill=color, width=t)
            self.canvas.create_line(c + g, c, c + g + s, c, fill=color, width=t)

    # --- Recoil Bloom & Automatic Hold Animation ---
    def on_click(self, x, y, button, pressed):
        if button == Button.left:
            self.holding_left = pressed
            if pressed and self.recoil_enabled and self.visible and not self.automatic_mode:
                self.recoil_offset = min(18.0, self.recoil_offset + 5.0)

    def animate_recoil(self):
        if not self.running:
            return

        if self.recoil_enabled and self.visible and self.automatic_mode and self.holding_left:
            if self.recoil_offset < 18.0:
                self.recoil_offset = min(18.0, self.recoil_offset + 1.1)
                self.draw_crosshair()
        elif self.recoil_offset > 0.1:
            self.recoil_offset = max(0.0, self.recoil_offset - 0.8)
            self.draw_crosshair()

        self.root.after(20, self.animate_recoil)

    # --- Hotkey Binding ---
    def bind_new_key(self, target):
        self.waiting_for_key = target
        if target == "toggle":
            self.toggle_key_btn.config(text="Press key...", bg="#eab308", fg="#18181b")
        else:
            self.close_key_btn.config(text="Press key...", bg="#eab308", fg="#18181b")

    def format_key_name(self, key):
        if hasattr(key, "name") and key.name:
            return key.name.upper()
        if hasattr(key, "char") and key.char:
            return key.char.upper()
        return str(key).replace("Key.", "").upper()

    def on_press(self, key):
        if not self.running:
            return
        if self.waiting_for_key == "toggle":
            self.toggle_key = key
            self.waiting_for_key = None
            name = self.format_key_name(key)
            self.root.after(
                0,
                lambda: self.toggle_key_btn.config(
                    text=f"Show Key: {name}", bg="#27272a", fg="#e4e4e7"
                ),
            )
            return

        if self.waiting_for_key == "close":
            self.close_key = key
            self.waiting_for_key = None
            name = self.format_key_name(key)
            self.root.after(
                0,
                lambda: self.close_key_btn.config(
                    text=f"Close Key: {name}", bg="#27272a", fg="#e4e4e7"
                ),
            )
            return

        if key == self.toggle_key:
            self.root.after(0, self.toggle_visible)
        elif self.close_key is not None and key == self.close_key:
            self.root.after(0, self.quit_app)

    def quit_app(self):
        self.running = False
        self.k_listener.stop()
        self.m_listener.stop()
        self.overlay.destroy()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    MichaelsCrosshairHUD().run()
