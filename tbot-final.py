import asyncio
import html
import io
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import wave
import zipfile
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import psutil
import pyaudio
from dotenv import load_dotenv

from mss import MSS
from PIL import Image

from telegram import BotCommand, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest

# ==================== LOAD CONFIG ====================
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is missing in .env")

ALLOWED_USER_IDS = {
    int(x.strip()) for x in os.getenv("ALLOWED_USER_IDS", "").split(",") if x.strip().isdigit()
}

PROXY_URL = os.getenv("PROXY_URL", "").strip() or None

# ==================== GLOBAL STATE ====================
DOWNLOAD_FOLDER = Path("received_files")
DOWNLOAD_FOLDER.mkdir(exist_ok=True)
TEMP_FOLDER = Path("temp_files")
TEMP_FOLDER.mkdir(exist_ok=True)

chat_cwd: dict[int, str] = {}
current_proxy = PROXY_URL

# Recording states
screen_recording = {"active": False, "thread": None, "file": None, "stop_event": None}
mic_recording = {"active": False, "thread": None, "frames": [], "file": None, "stop_event": None}

MAX_MESSAGE_LENGTH = 4000
MAX_FILE_SIZE = 45 * 1024 * 1024  # 45 MB


# ==================== SECURITY ====================
def is_authorized(update: Update) -> bool:
    user = update.effective_user
    return bool(user and user.id in ALLOWED_USER_IDS)


# ==================== HELPERS ====================
def get_cwd(chat_id: int) -> str:
    return chat_cwd.get(chat_id, os.getcwd())


def set_cwd(chat_id: int, path: str) -> None:
    chat_cwd[chat_id] = path


def run_system_command(command: str, cwd: str) -> str:
    try:
        if platform.system() == "Windows":
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                timeout=90,
                encoding="utf-8",
                errors="replace",
                cwd=cwd
            )
        else:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=90,
                encoding="utf-8",
                errors="replace",
                cwd=cwd
            )
        output = (result.stdout or "") + (result.stderr or "")
        return output.strip() or "[No output]"
    except subprocess.TimeoutExpired:
        return "[Error] Command timed out."
    except Exception as e:
        return f"[Error] {type(e).__name__}: {e}"


def create_zip_and_split(source: Path) -> list[Path]:
    zip_path = TEMP_FOLDER / f"{source.name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(source, arcname=source.name)

    parts = []
    with open(zip_path, "rb") as f:
        part_num = 1
        while True:
            chunk = f.read(MAX_FILE_SIZE)
            if not chunk:
                break
            part_path = TEMP_FOLDER / f"{source.name}.zip.part{part_num:03d}"
            with open(part_path, "wb") as pf:
                pf.write(chunk)
            parts.append(part_path)
            part_num += 1

    zip_path.unlink(missing_ok=True)
    return parts


# ==================== BASIC COMMANDS ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")
    await update.message.reply_text("Bot is online.\nUse /help to see all commands.")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    text = """
<b>Available Commands</b>

<b>Basic</b>
/start /help /cwd /screenshot /screenshot multi
/cmd &lt;command&gt;
/download &lt;path&gt;
/setproxy &lt;ip:port&gt;

<b>Built-in Features</b>
/wallpaper &lt;path&gt; – Change wallpaper
/screenrecord on|off – Screen recording
/webcam – Take photo from webcam
/webcam video – Record 8s video from webcam
/mic on|off – Microphone recording
/netinfo – Network information
/netinfo route – + Routing table
/sysinfo – Full system information
/sysusage – CPU / RAM / GPU / Network usage
/clipboard – Get clipboard content
/lock – Lock the workstation
/msg &lt;text&gt; – Show message box on screen

<b>Examples</b>
<code>/cmd whoami</code>
<code>/cmd cd C:\\Users</code>
<code>/wallpaper C:\\images\\bg.jpg</code>
<code>/screenrecord on</code>
"""
    await update.message.reply_text(text, parse_mode="HTML")


async def cwd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")
    current = get_cwd(update.effective_chat.id)
    await update.message.reply_text(f"Current directory:\n<code>{html.escape(current)}</code>", parse_mode="HTML")


# ==================== /cmd ====================

async def cmd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    if not context.args:
        return await update.message.reply_text("Usage: <code>/cmd whoami</code>", parse_mode="HTML")

    chat_id = update.effective_chat.id
    command = " ".join(context.args).strip()
    current = get_cwd(chat_id)

    # Handle cd specially
    if command.lower().startswith("cd"):
        target = command[2:].strip().strip('"').strip("'")
        if not target:
            return await update.message.reply_text(f"<code>{html.escape(current)}</code>", parse_mode="HTML")

        new_path = Path(target)
        if not new_path.is_absolute():
            new_path = Path(current) / new_path

        try:
            resolved = new_path.resolve()
            if resolved.is_dir():
                set_cwd(chat_id, str(resolved))
                await update.message.reply_text(f"Directory changed to:\n<code>{html.escape(str(resolved))}</code>", parse_mode="HTML")
            else:
                await update.message.reply_text("Directory not found.")
        except Exception as e:
            await update.message.reply_text(f"Error: {html.escape(str(e))}")
        return

    await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
    status = await update.message.reply_text(f"Executing...\n<code>{html.escape(command)}</code>", parse_mode="HTML")

    loop = asyncio.get_running_loop()
    output = await loop.run_in_executor(None, run_system_command, command, current)

    safe = html.escape(output)
    if len(safe) <= MAX_MESSAGE_LENGTH:
        await update.message.reply_text(f"<pre>{safe}</pre>", parse_mode="HTML")
    else:
        for i in range(0, len(safe), MAX_MESSAGE_LENGTH):
            await update.message.reply_text(f"<pre>{safe[i:i+MAX_MESSAGE_LENGTH]}</pre>", parse_mode="HTML")

    try:
        await status.delete()
    except Exception:
        pass


# ==================== SCREENSHOT ====================
async def screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Access Check
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    # Check multi monitor or not
    multi = bool(context.args and context.args[0].lower() == "multi")

    # Send upload photo action
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_PHOTO)
    await update.message.reply_text("Taking screenshot...")

    try:
        # Take Screenshot and Write it Memory
        with MSS() as sct:
            # All monitors
            if multi:
                for i, monitor in enumerate(sct.monitors[1:], 1):
                    # take raw screenshot
                    sct_img = sct.grab(monitor)
                    # convert raw screenshot to an image
                    img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                    # creates memory object and write png screenshot in there
                    bio = io.BytesIO()
                    bio.name = f"monitor_{i}.png"
                    img.save(bio, "PNG")
                    bio.seek(0)
                    # send screenshot to telegram
                    await update.message.reply_photo(photo=bio, caption=f"Monitor {i}")
            # Primary monitor only
            else:
                monitor = sct.monitors[1]
                sct_img = sct.grab(monitor)
                img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                bio = io.BytesIO()
                bio.name = "screenshot.png"
                img.save(bio, "PNG")
                bio.seek(0)
                await update.message.reply_photo(photo=bio, caption="Screenshot")
    except Exception as e:
        await update.message.reply_text(f"Error: {html.escape(str(e))}")


# ==================== WALLPAPER ====================
async def wallpaper(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    if not context.args:
        return await update.message.reply_text("Usage: <code>/wallpaper C:\\images\\bg.jpg</code>", parse_mode="HTML")

    path = " ".join(context.args).strip().strip('"').strip("'")
    if not Path(path).is_file():
        return await update.message.reply_text("File not found.")

    try:
        # Using Windows API via PowerShell (most reliable)
        cmd = f'''
        Add-Type -TypeDefinition @"
        using System;
        using System.Runtime.InteropServices;
        public class Wallpaper {{
            [DllImport("user32.dll", CharSet = CharSet.Auto)]
            public static extern int SystemParametersInfo(int uAction, int uParam, string lpvParam, int fuWinIni);
        }}
"@
        [Wallpaper]::SystemParametersInfo(20, 0, "{path}", 3)
        '''
        run_system_command(cmd, os.getcwd())
        await update.message.reply_text("Wallpaper changed successfully.")
    except Exception as e:
        await update.message.reply_text(f"Error: {html.escape(str(e))}")


# ==================== SCREEN RECORDING ====================
def _screen_record_worker(stop_event: threading.Event, output_file: str):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    with MSS() as sct:
        monitor = sct.monitors[1]
        width, height = monitor["width"], monitor["height"]
        out = cv2.VideoWriter(output_file, fourcc, 10.0, (width, height))

        while not stop_event.is_set():
            img = sct.grab(monitor)
            frame = np.array(Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX"))
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            out.write(frame)
            time.sleep(0.05)

        out.release()


async def screenrecord(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    if not context.args or context.args[0].lower() not in ("on", "off"):
        return await update.message.reply_text("Usage: /screenrecord on | /screenrecord off")

    action = context.args[0].lower()

    if action == "on":
        if screen_recording["active"]:
            return await update.message.reply_text("Screen recording is already running.")

        filename = TEMP_FOLDER / f"screen_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        stop_event = threading.Event()
        t = threading.Thread(target=_screen_record_worker, args=(stop_event, str(filename)), daemon=True)
        t.start()

        screen_recording.update({"active": True, "thread": t, "file": filename, "stop_event": stop_event})
        await update.message.reply_text("Screen recording started.\nUse /screenrecord off to stop.")

    else:  # off
        if not screen_recording["active"]:
            return await update.message.reply_text("No active screen recording.")

        screen_recording["stop_event"].set()
        screen_recording["thread"].join(timeout=5)
        screen_recording["active"] = False

        file_path = screen_recording["file"]
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_VIDEO)

        try:
            with open(file_path, "rb") as f:
                await update.message.reply_video(video=f, caption="Screen recording")
        except Exception as e:
            await update.message.reply_text(f"Error sending video: {html.escape(str(e))}")
        finally:
            file_path.unlink(missing_ok=True)


# ==================== WEBCAM ====================
# `/webcam` => Picture Capturing
# `/webcam video` => Video Capturing
async def webcam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    # Check Video mode or Picture Mode
    is_video = bool(context.args and context.args[0].lower() == "video")

    # Send Recording Status (Based on Video mode or Picture mode)
    await context.bot.send_chat_action(
        update.effective_chat.id,
        ChatAction.UPLOAD_VIDEO if is_video else ChatAction.UPLOAD_PHOTO
    )

    # Connect to Camera (webcam)
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return await update.message.reply_text("Cannot open webcam.")

    try:
        # Start Recording Video
        if is_video:
            # Create a Video File
            filename = TEMP_FOLDER / f"webcam_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")

            # Video Specification
            out = cv2.VideoWriter(str(filename), fourcc, 15.0, (640, 480))

            # Recording Loop
            start = time.time()
            while time.time() - start < 8:  # 8 seconds
                ret, frame = cap.read()
                if ret:
                    out.write(frame)
                else:
                    break

            # Release Camera
            out.release()
            cap.release()

            # Save Video and Send to telegram
            with open(filename, "rb") as f:
                await update.message.reply_video(video=f, caption="Webcam video (8s)")
            # remove temp video file
            filename.unlink(missing_ok=True)

        # Taking Picture
        else:
            # read a frame from webcam
            ret, frame = cap.read()
            cap.release()
            if not ret:
                return await update.message.reply_text("Failed to capture image.")

            # write frame to a buffer in memory
            _, buffer = cv2.imencode(".jpg", frame)
            bio = io.BytesIO(buffer)
            bio.name = "webcam.jpg"
            await update.message.reply_photo(photo=bio, caption="Webcam photo")
    except Exception as e:
        await update.message.reply_text(f"Error: {html.escape(str(e))}")
    finally:
        cap.release()



# ==================== MICROPHONE ====================
def _mic_record_worker(stop_event: threading.Event, frames_list: list):
    CHUNK = 1024
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    RATE = 44100

    p = pyaudio.PyAudio()
    stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)

    while not stop_event.is_set():
        data = stream.read(CHUNK, exception_on_overflow=False)
        frames_list.append(data)

    stream.stop_stream()
    stream.close()
    p.terminate()


async def mic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    if not context.args or context.args[0].lower() not in ("on", "off"):
        return await update.message.reply_text("Usage: /mic on | /mic off")

    action = context.args[0].lower()

    if action == "on":
        if mic_recording["active"]:
            return await update.message.reply_text("Microphone is already recording.")

        frames = []
        stop_event = threading.Event()
        t = threading.Thread(target=_mic_record_worker, args=(stop_event, frames), daemon=True)
        t.start()

        mic_recording.update({"active": True, "thread": t, "frames": frames, "stop_event": stop_event})
        await update.message.reply_text("Microphone recording started.\nUse /mic off to stop.")

    else:
        if not mic_recording["active"]:
            return await update.message.reply_text("No active microphone recording.")

        mic_recording["stop_event"].set()
        mic_recording["thread"].join(timeout=3)
        mic_recording["active"] = False

        frames = mic_recording["frames"]
        filename = TEMP_FOLDER / f"mic_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"

        wf = wave.open(str(filename), "wb")
        wf.setnchannels(1)
        wf.setsampwidth(pyaudio.PyAudio().get_sample_size(pyaudio.paInt16))
        wf.setframerate(44100)
        wf.writeframes(b"".join(frames))
        wf.close()

        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_VOICE)
        try:
            with open(filename, "rb") as f:
                await update.message.reply_voice(voice=f, caption="Microphone recording")
        except Exception as e:
            await update.message.reply_text(f"Error: {html.escape(str(e))}")
        finally:
            filename.unlink(missing_ok=True)


# ==================== NETWORK INFO ====================
async def netinfo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)

    show_route = bool(context.args and context.args[0].lower() == "route")

    info = []
    info.append("=== Network Interfaces ===")
    for name, addrs in psutil.net_if_addrs().items():
        info.append(f"\n[{name}]")
        for addr in addrs:
            if addr.family.name == "AF_INET":
                info.append(f"  IPv4: {addr.address}")
                info.append(f"  Netmask: {addr.netmask}")
            elif addr.family.name == "AF_INET6":
                info.append(f"  IPv6: {addr.address}")

    # Public IP
    try:
        public = subprocess.check_output(
            ["powershell", "-Command", "(Invoke-RestMethod -Uri 'https://api.ipify.org')"],
            text=True, timeout=10
        ).strip()
        info.append(f"\nPublic IP: {public}")
    except Exception:
        info.append("\nPublic IP: (failed to fetch)")

    if show_route:
        info.append("\n=== Routing Table ===")
        route = run_system_command("route print", os.getcwd())
        info.append(route)

    text = "\n".join(info)
    safe = html.escape(text)
    if len(safe) <= MAX_MESSAGE_LENGTH:
        await update.message.reply_text(f"<pre>{safe}</pre>", parse_mode="HTML")
    else:
        for i in range(0, len(safe), MAX_MESSAGE_LENGTH):
            await update.message.reply_text(f"<pre>{safe[i:i+MAX_MESSAGE_LENGTH]}</pre>", parse_mode="HTML")


# ==================== SYSTEM INFO ====================
async def sysinfo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)

    uname = platform.uname()
    info = [
        "=== System Information ===",
        f"OS: {uname.system} {uname.release}",
        f"Version: {uname.version}",
        f"Machine: {uname.machine}",
        f"Processor: {uname.processor}",
        f"Hostname: {uname.node}",
        f"Python: {platform.python_version()}",
        "",
        f"CPU Cores (Physical): {psutil.cpu_count(logical=False)}",
        f"CPU Cores (Logical): {psutil.cpu_count(logical=True)}",
        f"RAM Total: {psutil.virtual_memory().total // (1024**3)} GB",
        f"Boot Time: {datetime.fromtimestamp(psutil.boot_time()).strftime('%Y-%m-%d %H:%M:%S')}",
    ]

    text = "\n".join(info)
    await update.message.reply_text(f"<pre>{html.escape(text)}</pre>", parse_mode="HTML")


# ==================== SYSTEM USAGE ====================
async def sysusage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)

    cpu = psutil.cpu_percent(interval=1)
    ram = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    net = psutil.net_io_counters()

    info = [
        "=== Real-time Usage ===",
        f"CPU Usage: {cpu}%",
        f"RAM Usage: {ram.percent}% ({ram.used // (1024**2)} MB / {ram.total // (1024**2)} MB)",
        f"Disk Usage: {disk.percent}%",
        f"Network Sent: {net.bytes_sent // (1024**2)} MB",
        f"Network Recv: {net.bytes_recv // (1024**2)} MB",
    ]

    # Try GPU info (best effort)
    try:
        import pynvml
        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        gpu_name = pynvml.nvmlDeviceGetName(handle)
        util = pynvml.nvmlDeviceGetUtilizationRates(handle)
        temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
        info.append(f"GPU: {gpu_name}")
        info.append(f"GPU Usage: {util.gpu}%")
        info.append(f"GPU Temp: {temp}°C")
        pynvml.nvmlShutdown()
    except Exception:
        info.append("GPU: (not available or no NVIDIA GPU)")

    text = "\n".join(info)
    await update.message.reply_text(f"<pre>{html.escape(text)}</pre>", parse_mode="HTML")


# ==================== EXTRA USEFUL COMMANDS ====================
async def clipboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")
    output = run_system_command("Get-Clipboard", os.getcwd())
    await update.message.reply_text(f"<pre>{html.escape(output)}</pre>", parse_mode="HTML")


async def lock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")
    run_system_command("rundll32.exe user32.dll,LockWorkStation", os.getcwd())
    await update.message.reply_text("Workstation locked.")


async def msg_box(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")
    if not context.args:
        return await update.message.reply_text("Usage: /msg Hello from bot")
    text = " ".join(context.args)
    # Escape for PowerShell
    safe_text = text.replace('"', '`"')
    cmd = f'Add-Type -AssemblyName UserInterface; [System.Windows.MessageBox]::Show("{safe_text}")'
    run_system_command(cmd, os.getcwd())
    await update.message.reply_text("Message box displayed.")


# ==================== DOWNLOAD + MEDIA + PROXY + KILL ====================
async def download_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")
    if not context.args:
        return await update.message.reply_text("Usage: <code>/download C:\\file.txt</code>", parse_mode="HTML")

    path = Path(" ".join(context.args).strip().strip('"').strip("'"))
    if not path.is_file():
        return await update.message.reply_text("File not found.")

    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_DOCUMENT)

    try:
        if path.stat().st_size <= MAX_FILE_SIZE:
            with path.open("rb") as f:
                await update.message.reply_document(document=f, filename=path.name)
        else:
            await update.message.reply_text("Large file → compressing & splitting...")
            parts = create_zip_and_split(path)
            await update.message.reply_text(f"Sending {len(parts)} parts...")
            for i, part in enumerate(parts, 1):
                with part.open("rb") as f:
                    await update.message.reply_document(document=f, filename=part.name, caption=f"Part {i}/{len(parts)}")
                part.unlink(missing_ok=True)
    except Exception as e:
        await update.message.reply_text(f"Error: {html.escape(str(e))}")


async def handle_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    msg = update.message
    file = original_name = None

    if msg.document:
        file = await msg.document.get_file()
        original_name = msg.document.file_name
    elif msg.photo:
        file = await msg.photo[-1].get_file()
        original_name = f"photo_{msg.photo[-1].file_unique_id}.jpg"
    elif msg.video:
        file = await msg.video.get_file()
        original_name = msg.video.file_name or f"video_{msg.video.file_unique_id}.mp4"
    elif msg.audio or msg.voice:
        file = await (msg.audio or msg.voice).get_file()
        original_name = getattr(msg.audio, "file_name", None) or f"audio_{file.file_unique_id}.mp3"
    else:
        return

    if not original_name:
        original_name = f"file_{file.file_unique_id}"

    save_path = DOWNLOAD_FOLDER / original_name
    counter = 1
    while save_path.exists():
        save_path = DOWNLOAD_FOLDER / f"{Path(original_name).stem}_{counter}{Path(original_name).suffix}"
        counter += 1

    try:
        await file.download_to_drive(custom_path=save_path)
        await update.message.reply_text(f"Saved:\n<code>{html.escape(str(save_path.resolve()))}</code>", parse_mode="HTML")
    except Exception as e:
        await update.message.reply_text(f"Error: {html.escape(str(e))}")


async def setproxy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text("Access denied.")

    global current_proxy
    if not context.args:
        return await update.message.reply_text(f"Current proxy: <code>{html.escape(str(current_proxy))}</code>", parse_mode="HTML")

    new_proxy = context.args[0].strip()
    if not new_proxy.startswith(("http://", "socks5://")):
        new_proxy = "http://" + new_proxy
    current_proxy = new_proxy
    await update.message.reply_text(f"Proxy set to <code>{html.escape(current_proxy)}</code>\nRestart recommended.", parse_mode="HTML")


async def killall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return
    await update.message.reply_text("Kill switch activated. Shutting down...")
    await asyncio.sleep(1)
    os._exit(0)


# ==================== POST INIT ====================
async def post_init(app: Application):
    commands = [
        BotCommand("start", "Start the bot"),
        BotCommand("help", "Show help"),
        BotCommand("cmd", "Run system command"),
        BotCommand("screenshot", "Take screenshot"),
        BotCommand("wallpaper", "Change wallpaper"),
        BotCommand("screenrecord", "Screen record on/off"),
        BotCommand("webcam", "Webcam photo/video"),
        BotCommand("mic", "Microphone on/off"),
        BotCommand("netinfo", "Network information"),
        BotCommand("sysinfo", "System information"),
        BotCommand("sysusage", "CPU/RAM/GPU usage"),
        BotCommand("download", "Download file from PC"),
        BotCommand("cwd", "Current directory"),
        BotCommand("clipboard", "Get clipboard"),
        BotCommand("lock", "Lock workstation"),
    ]
    await app.bot.set_my_commands(commands)


# ==================== MAIN ====================
def main():
    print("=" * 55)
    print(" Telegram Remote Administration Bot ")
    print(f" Platform  : {platform.system()}")
    print(f" Proxy     : {current_proxy or 'None'}")
    print(f" Access for: {ALLOWED_USER_IDS}")
    print("=" * 55)

    request = HTTPXRequest(proxy=current_proxy, connect_timeout=30, read_timeout=30) if current_proxy else None
    builder = ApplicationBuilder().token(BOT_TOKEN).post_init(post_init)
    if request:
        builder = builder.request(request)

    app = builder.build()

    # Register handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("cmd", cmd_command))
    app.add_handler(CommandHandler("cwd", cwd_command))
    app.add_handler(CommandHandler("screenshot", screenshot))
    app.add_handler(CommandHandler("wallpaper", wallpaper))
    app.add_handler(CommandHandler("screenrecord", screenrecord))
    app.add_handler(CommandHandler("webcam", webcam))
    app.add_handler(CommandHandler("mic", mic))
    app.add_handler(CommandHandler("netinfo", netinfo))
    app.add_handler(CommandHandler("sysinfo", sysinfo))
    app.add_handler(CommandHandler("sysusage", sysusage))
    app.add_handler(CommandHandler("download", download_file))
    app.add_handler(CommandHandler("setproxy", setproxy))
    app.add_handler(CommandHandler("clipboard", clipboard))
    app.add_handler(CommandHandler("lock", lock))
    app.add_handler(CommandHandler("msg", msg_box))
    app.add_handler(CommandHandler("killall", killall))  # hidden

    media_filter = filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO | filters.VOICE
    app.add_handler(MessageHandler(media_filter, handle_media))

    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()