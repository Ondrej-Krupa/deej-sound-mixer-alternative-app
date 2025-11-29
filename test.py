import serial
import serial.tools.list_ports
import tkinter as tk
from tkinter import ttk, messagebox
import yaml
import os
import threading
from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume, IAudioEndpointVolume
import ctypes
import subprocess
import sys
import pystray
from pystray import MenuItem as item
from PIL import Image, ImageDraw
from comtypes import CLSCTX_ALL

# BAUD rate
BAUD_RATE = 9600

# Cesta ke config.yaml
if getattr(sys, 'frozen', False):
    base_path = os.path.dirname(sys.executable)
else:
    base_path = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(base_path, "config.yaml")

# Nacteni konfigurace
def load_config():
    if not os.path.exists(CONFIG_PATH):
        return None
    with open(CONFIG_PATH, "r") as file:
        try:
            return yaml.safe_load(file)
        except yaml.YAMLError:
            return None

# Hlasitost aplikací
def set_volume(app_exe_names, volume):
    sessions = AudioUtilities.GetAllSessions()
    for session in sessions:
        volume_control = session._ctl.QueryInterface(ISimpleAudioVolume)
        if session.Process and session.Process.name() in app_exe_names:
            volume_control.SetMasterVolume(max(0.0, min(volume / 100.0, 1.0)), None)

# Hlasitost systému (master)
def set_output_volume(volume):
    devices = AudioUtilities.GetSpeakers()
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    volume_interface = interface.QueryInterface(IAudioEndpointVolume)
    volume_interface.SetMasterVolumeLevelScalar(volume / 100.0, None)

# Otevře config.yaml
def open_config():
    subprocess.run(["notepad", CONFIG_PATH])

# Restartuje aplikaci
def restart_app():
    python = sys.executable
    os.execl(python, python, *sys.argv)

# Chybové okno
def show_error_message(message):
    error_window = tk.Toplevel()
    error_window.title("Chyba")
    ttk.Label(error_window, text=message).pack(padx=10, pady=10)
    ttk.Button(error_window, text="OK", command=error_window.destroy).pack(pady=10)

# Hlavní menu
def create_main_menu():
    global root
    root = tk.Tk()
    root.title("Hlavní menu")
    root.geometry("300x300")

    ttk.Button(root, text="Start", command=start_application).pack(pady=10)
    ttk.Button(root, text="Otevřít config.yaml", command=open_config).pack(pady=10)
    ttk.Button(root, text="Restartovat aplikaci", command=restart_app).pack(pady=10)
    ttk.Button(root, text="Minimalizovat", command=minimize_window).pack(pady=10)

    root.mainloop()

# Spuštění aplikace
def start_application():
    config = load_config()
    if config is None:
        show_error_message("Soubor config.yaml nenalezen nebo obsahuje chybu!")
        return

    root.destroy()
    create_main_application(config)

# GUI ekvalizéru
def create_main_application(config):
    app_window = tk.Tk()
    app_window.title("Zvukový ekvalizér")
    app_window.geometry("450x550")

    # -------------------------
    #  Výběr COM portu
    # -------------------------
    ports = [port.device for port in serial.tools.list_ports.comports()]
    com_var = tk.StringVar()
    com_var.set(ports[0] if ports else "")

    frame_com = ttk.Frame(app_window)
    frame_com.pack(pady=10)

    ttk.Label(frame_com, text="Vyber COM port:").pack(side=tk.LEFT, padx=5)
    com_select = ttk.Combobox(frame_com, textvariable=com_var, values=ports, width=10)
    com_select.pack(side=tk.LEFT)

    # ★ Ikona připojení
    status_icon = tk.Label(frame_com, text="🔴", font=("Arial", 14))
    status_icon.pack(side=tk.LEFT, padx=10)

    ser = None

    def connect_serial():
        nonlocal ser
        try:
            ser = serial.Serial(com_var.get(), BAUD_RATE, timeout=1)
            print("Připojeno k", com_var.get())
            status_icon.config(text="🟢")
        except Exception as e:
            print("Nelze se připojit k", com_var.get(), e)
            ser = None
            status_icon.config(text="🔴")

    ttk.Button(app_window, text="Připojit k COM", command=connect_serial).pack(pady=5)


    # -------------------------
    #  Slidery aplikací
    # -------------------------
    sliders = []
    volume_mapping = []
    previous_values = [0] * len(config)

    config_order = ["Media", "Discord", "Games", "Internet", "master"]
    sorted_items = [(k, config[k]) for k in config_order if k in config]

    for i, (slider_name, app_list) in enumerate(sorted_items):
        frame = ttk.Frame(app_window)
        frame.pack(pady=10)

        label = ttk.Label(frame, text=f"{slider_name}")
        label.pack(side=tk.LEFT, padx=5)

        slider = ttk.Scale(frame, from_=100, to=0, orient=tk.HORIZONTAL, length=300)
        slider.pack(side=tk.LEFT, padx=5)
        sliders.append(slider)

        if slider_name.lower() == "master":
            volume_mapping.append(set_output_volume)
        else:
            volume_mapping.append(lambda v, apps=app_list: set_volume(apps, v))

    # -------------------------
    #  Aktualizace sliderů
    # -------------------------
    def update_sliders(data):
        values = data.split("|")
        if len(values) == len(sliders):
            for i, slider in enumerate(sliders):
                try:
                    new_value = int((int(values[i]) / 1023.0) * 100)
                    if new_value != previous_values[i]:
                        slider.set(new_value)
                        volume_mapping[i](new_value)
                        previous_values[i] = new_value
                except ValueError:
                    continue

    # -------------------------
    #  Čtení dat ze série
    # -------------------------
    def read_serial_data():
        while True:
            if ser and ser.is_open and ser.in_waiting:
                try:
                    line = ser.readline().decode("utf-8").strip()
                    app_window.after(0, update_sliders, line)
                except:
                    pass

    serial_thread = threading.Thread(target=read_serial_data, daemon=True)
    serial_thread.start()

    # -------------------------
    #  Ovládací tlačítka
    # -------------------------
    ttk.Button(app_window, text="Otevřít config.yaml", command=open_config).pack(pady=10)
    ttk.Button(app_window, text="Restartovat aplikaci", command=restart_app).pack(pady=10)
    ttk.Button(app_window, text="Zpět do menu", command=lambda: switch_to_menu(app_window, ser)).pack(pady=10)
    ttk.Button(app_window, text="Minimalizovat", command=minimize_window).pack(pady=10)

    app_window.mainloop()

# Přepnutí zpět do menu
def switch_to_menu(app_window, ser=None):
    if ser:
        ser.close()
    app_window.destroy()
    create_main_menu()

# Minimalizace do tray
def minimize_window(_=None):
    for widget in tk._default_root.winfo_children():
        if isinstance(widget, (tk.Toplevel, tk.Tk)):
            widget.withdraw()
    tk._default_root.withdraw()
    create_tray_icon()

def create_tray_icon():
    icon_image = Image.new('RGB', (64, 64), color=(0, 0, 0))
    draw = ImageDraw.Draw(icon_image)
    draw.rectangle([0, 0, 64, 64], fill=(0, 0, 255))

    def restore_window(icon, item):
        for widget in tk._default_root.winfo_children():
            if isinstance(widget, (tk.Toplevel, tk.Tk)):
                widget.deiconify()
        tk._default_root.deiconify()
        icon.stop()

    icon = pystray.Icon("ZVUK_APP", icon_image, menu=pystray.Menu(item('Obnovit', restore_window)))
    threading.Thread(target=icon.run, daemon=True).start()

# Spustit hlavní menu
create_main_menu()
