#### ----- Imports ----- ####
import time

# For Security & Dotenv
from dotenv import load_dotenv
from os import getenv, getcwd
import os
import json

import asyncio
# For Run System Commands
from subprocess import run, getoutput, TimeoutExpired
import subprocess
import html

# For Telegram Connection
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
# HTTPXRequest for Proxy support
from telegram.request import HTTPXRequest

#for screenshot
import io
from mss import MSS
from PIL import Image

import pathlib # For path Handling
from pathlib import Path

# For Wallpaper(Windows API)
import ctypes
from ctypes import wintypes
# for linux Wallpaper
import shutil

import platform # for os command and sysinfo

#for sysinfo
import psutil
from datetime import datetime

# for webcam
import cv2

# for multithreading
import threading
import asyncio
import queue
import sys

# for Audio (mic)
import pyaudio
import wave
from pydub import AudioSegment

#### ----- Load CONSTANTS from .env ----- ####
load_dotenv()
# --- Get Allowed USER IDs - Method 1
# Read String and Convert it to List
allowed_ids_str = getenv("ALLOWED_USER_IDS", "[]") # Define default value
ALLOWED_USER_IDS = set(json.loads(allowed_ids_str))

# --- Get Allowed USER IDs - Method 2
# ALLOWED_USER_ID = {
#     int(x.strip())
#     for x in getenv("ALLOWED_USER_ID", "").split(",")
#     if x.strip().isdigit()
# }
# How Define in .env
#ALLOWED_USER_ID=9135401858,2365986,2368989

# --- Get Bot Token
BOT_TOKEN = getenv("TELEGRAM_TOKEN")
BOT_TOKEN = str(BOT_TOKEN)

# --- Get Proxy URL
#PROXY_URL = getenv("PROXY_URL")
PROXY_URL = getenv("PROXY_URL", "").strip() or None

#### ----- Global Configuration ----- ####
# Chunking Length
MAX_MESSAGE_LENGTH = 4000

# Temp Folder for Some Operations (webcam, zip, screenrecord,...)
TEMP_FOLDER = Path("temp_files")

# Recording Status
mic_recording = {
    "active": False,
    "thread": None,
    "file": None,
    "stop_event": None,
    "ready_event": None,
    "errors": None
}
MAX_MIC_DURATION = 60 * 60  # 60 Minutes

# Load ffmpeg in /bin/ffmpeg.exe - used for /mic
if getattr(sys, "frozen", False):
    FFMPEG_PATH = Path(sys._MEIPASS) / "bin" / "ffmpeg.exe"
else:
    FFMPEG_PATH = Path(__file__).parent / "bin" / "ffmpeg.exe"

#### ----- Security Mechanism ----- ####
def is_authorized(update: Update) -> bool:
    # Users , Users from Group or Channel, Clickable
    user = update.effective_user
    # for bot which do not have USER ID
    if user is None:
        return False

    # Check USER ID in the ALLOWED_USER_IDS or not
    # if define = True | if not define = False
    return user.id in ALLOWED_USER_IDS

#### ----- Functions for Commands ----- ####

# ==================== START - /start ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    await update.message.reply_text(f"""
        Hello! Welcome to your bot.\n
        - Telegram Bot Running...\n
        - Operation System: {platform.system()}\n
        - Allow Access for: {ALLOWED_USER_IDS}\n
        """)

# ==================== HELP - /help ====================
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    help_text = """
            <b>Available commands</b>

            <b> Basic Commands </b>            
            <code>/start</code>  - Start the bot
            <code>/help</code>   - Show this help message 

            <b> Command Execution </b>
            <code>/cmd</code>  -  Run system command based on OS(PowerShell on Windows / shell on Linux/macOS)
            Example: <code>/cmd ipconfig</code> - <code>/cmd whoami</code>

            <b> Custom Functions </b>
            <code>/clipboard</code>   -  Get Clipboard Data 
            <code>/screenshot</code>  - Take Screenshot from Primary Monitor
            <code>/screenshot multi</code>  - Take Screenshot from All Monitors
            <code>/wallpaper IMAGE_PATH</code>  - Take Screenshot from All Monitors
            Example: <code>/wallpaper "F:\My-Pictures\Wallpaper\space.jpg"</code>
            <code>/webcam</code>  - Take Picture from webcam
            <code>/webcam video</code>  - Take Video from webcam (8 Second)
            <code>/webcam video SECOND</code>  - Take Video from webcam - Custom Second
            Example: <code>"/webcam video 25"</code>
            
            <b> Test </b>
            <pre>
            /clipboard   -  Get Clipboard Data 
            /screenshot  - Take Screenshot from Primary Monitor
            /screenshot multi  - Take Screenshot from All Monitors
            </pre>
            """

    await update.message.reply_text(
        help_text,
        parse_mode="HTML"
    )

# ==================== ECHO User Message - /echo ====================
async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ send user message to user """
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    echo_text = update.message.text
    echo_text = echo_text.split("/echo")
    await update.message.reply_text(echo_text[1])

# ==================== Clipboard - /clipboard ====================
async def get_clipboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ Obtain Clipboard Data and send it to telegram """
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    clipbrd = run(["powershell.exe", "-NoProfile", "-command", "get-clipboard"],
                  capture_output=True,
                  text=True)
    await update.message.reply_text(f"Cipboard: \n {clipbrd.stdout}")

    # if clipbrd.stderr:
    #     await update.message.reply_text(f"Cipboard: \n {clipbrd.stderr}")
    # else:
    #     await update.message.reply_text(f"Cipboard: \n {clipbrd.stdout}")

# ==================== Run System Commands - /cmd ====================
async def run_system_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ below function used for running shell commands based on os """
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    # print(context.args)
    command = " ".join(context.args).strip()
    # print(command)
    # user_cmd = update.message.text
    # user_cmd = str(user_cmd).split("/cmd")
    try:
        if platform.system() == "Windows":
            output = run(["powershell", "-NoProfile", "-command", command],
                         capture_output=True,
                         text=True,
                         encoding="utf-8",
                         timeout=60,
                         errors="replace")
        else:
            output = run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=60,
                encoding="utf-8",
                errors="replace",
            )

        result = ""
        if output.stdout:
            result += output.stdout
            await update.message.reply_text(f"Command Response:\n {result}")

        elif output.stderr:
            result += "\n[ERROR]\n" + output.stderr
            await update.message.reply_text(f"Error:\n {result}")

        elif not output.stdout.strip():
            result = "[Command executed successfully - no output]"
            await update.message.reply_text(result)

        #await context.bot.send_chat_action(ChatAction.TYPING)
        #status = await update.message.reply_text(f"Executing...\n<code>{html.escape(command)}</code>", parse_mode="HTML")

        # if output.returncode == 0:
        #     await update.message.reply_text(f"Command Response:\n {output.stdout}")
        # else:
        #     await update.message.reply_text(f"Error:\n {output.stderr}")
    except TimeoutExpired:
        await update.message.reply_text("[ERROR] Command timed out after 60 seconds.")

    except Exception as e:
        await update.message.reply_text(f"[ERROR]\n {e}")

# ==================== SCREENSHOT-PRIMARY - /screenshot-primary ====================
async def screenshot_primary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ take screenshot from primary monitor or all monitors and send it to telegram bot. """
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    # send upload photo status
    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.UPLOAD_PHOTO
    )
    await update.message.reply_text("Taking screenshot...")

    try:
        with MSS() as sct:
            monitor = sct.monitors[1]
            sct_img = sct.grab(monitor)
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

            bio = io.BytesIO()
            bio.name = "screenshot.png"
            img.save(bio, "PNG")
            bio.seek(0)

        await update.message.reply_photo(photo=bio, caption="Screenshot")
    except Exception as e:
        await update.message.reply_text(f"Error taking screenshot:\n{e}")

# ==================== SCREENSHOT - /screenshot ====================
async def screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    # if user send /screenshot count
    if context.args and context.args[0].lower() == "count":
        # create MSS object and calculate monitor counts
        with MSS() as sct:
            monitor_counts = len(sct.monitors) - 1
        # send monitor counts and return
        await update.message.reply_text(f"Number of Monitors: {monitor_counts}")
        return


    # Check multi monitor or not , if User enter `/screenshot multi` then multi=True
    multi = bool(context.args and context.args[0].lower() == "multi")

    # Send upload photo action and status
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_PHOTO)
    if multi:
        await update.message.reply_text("Taking screenshot from All Monitors...")
    else:
        await update.message.reply_text("Taking screenshot from Primary Monitor...")

    try:
        # Create Screenshot
        with MSS() as sct:
            # All monitors
            if multi:
                for i, monitor in enumerate(sct.monitors[1:], 1):
                    # take raw screenshot
                    sct_img = sct.grab(monitor)
                    # convert raw screenshot to an image
                    img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                    # create buffer io object (memory)
                    bio = io.BytesIO()
                    # save png screenshot in memory
                    bio.name = f"monitor_{i}.png"
                    img.save(bio, "PNG")
                    # set seek on start of buffer
                    bio.seek(0)
                    await update.message.reply_photo(photo=bio, caption=f"Monitor {i}")
            # Primary monitor only - multi=False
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


# =============== Helper Functions for Wallpaper ================
def set_wallpaper_win(path: str) -> bool:
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT,
        wintypes.UINT,
        wintypes.LPCWSTR,
        wintypes.UINT
    ]

    user32.SystemParametersInfoW.restype = wintypes.BOOL

    success = user32.SystemParametersInfoW(20, 0, path, 3)
    if not success:
        return False
    return True

def set_wallpaper_linux(path: str) -> bool:
    # resolved path
    path = str(pathlib.Path(path).resolve())
    # if file not found
    if not pathlib.Path(path).is_file():
        return False

    # Obtain Desktop Environment using Environment Variable
    desktop = " ".join([
        os.environ.get("XDG_CURRENT_DESKTOP", ""),
        os.environ.get("XDG_SESSION_DESKTOP", ""),
        os.environ.get("DESKTOP_SESSION", "")
    ]).lower()

    # Run System Command Function (For linux)
    def run_wallpaper_cmd(cmd):
        if not shutil.which(cmd[0]):
            return False

        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                timeout=10
            ).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    # GNOME
    if "gnome" in desktop:
        uri = pathlib.Path(path).as_uri()

        if not run_wallpaper_cmd([
            "gsettings", "set",
            "org.gnome.desktop.background",
            "picture-uri", uri
        ]): return False

        # Set dark-mode wallpaper when supported
        run_wallpaper_cmd([
            "gsettings", "set",
            "org.gnome.desktop.background",
            "picture-uri-dark", uri
        ])

        return True

    # Hyprland
    if "hyprland" in desktop:
        return run_wallpaper_cmd([
            "hyprctl", "hyprpaper", "wallpaper",
            f",{path},cover"
        ])

    # KDE Plasma
    if "kde" in desktop or "plasma" in desktop:
        return run_wallpaper_cmd(["plasma-apply-wallpaperimage", path])

    # Cinnamon
    if "cinnamon" in desktop:
        return run_wallpaper_cmd([
            "gsettings", "set",
            "org.cinnamon.desktop.background",
            "picture-uri", pathlib.Path(path).as_uri()
        ])

    # XFCE
    if "xfce" in desktop:
        if not shutil.which("xfconf-query"):
            return False

        try:
            result = subprocess.run(
                ["xfconf-query", "-c", "xfce4-desktop", "-l"],
                capture_output=True,
                text=True,
                timeout=10
            )

            if result.returncode != 0:
                return False

            properties = [
                p for p in result.stdout.splitlines()
                if p.endswith("/last-image")
            ]

            if not properties:
                return False

            return all(
                run_wallpaper_cmd([
                    "xfconf-query", "-c", "xfce4-desktop",
                    "-p", prop, "-s", path
                ])
                for prop in properties
            )

        except (OSError, subprocess.TimeoutExpired):
            return False

    # MATE
    if "mate" in desktop:
        return run_wallpaper_cmd([
            "gsettings", "set",
            "org.mate.background",
            "picture-filename", path
        ])

    return False

# ==================== WALLPAPER ====================
async def wallpaper(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    # if path not entered
    if not context.args:
        return await update.message.reply_text("[Usage] <code>/wallpaper C:\\images\\bg.jpg</code>", parse_mode="HTML")

    # extract PATH of Wallpaper from command
    path = " ".join(context.args).strip().strip('"').strip("'")

    # if file not founf
    if not pathlib.Path(path).is_file():
        return await update.message.reply_text(f"[Warning ⚠️] <b>File <code>{html.escape(str(path))}</code> not found</b>.",
                                               parse_mode="HTML")

    try:
        # Using Windows API via ctypes
        if platform.system() == "Windows":
            if set_wallpaper_win(path):
                await update.message.reply_text(
                    f"[OK ✅] <b>Wallpaper changed successfully on {platform.system()} </b>.\n\nWallpaper Path:\n <code>{html.escape(str(path))}</code>",
                    parse_mode="HTML")
            else:
                await update.message.reply_text(f"[Error ⛔] {html.escape(str(output.stderr))}", parse_mode="HTML")

        # Using Linux Shell Commands based on Desktop Environment
        else:
            if set_wallpaper_linux(path):
                await update.message.reply_text(
                    f"[OK ✅] <b>Wallpaper changed successfullyon {platform.system()} </b>.\n\nWallpaper Path:\n <code>{html.escape(str(path))}</code>",
                    parse_mode="HTML")
            else:
                await update.message.reply_text(f"[Error ⛔] {html.escape(str(output.stderr))}", parse_mode="HTML")

    except Exception as e:
        await update.message.reply_text(f"[Error ⛔]: {html.escape(str(e))}")


# ==================== WEBCAM ====================
# `/webcam` => Picture Capturing
# `/webcam video` => Video Capturing (8 second)
# `/webcam video SECOND` => Video Capturing (custom second)

# /webcam - Optimized version
async def webcam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't have access to this Bot.")
        return

    # Create temp directory if not exist
    TEMP_FOLDER.mkdir(exist_ok=True)

    # Check Video mode or Picture Mode
    is_video = bool(context.args and context.args[0].lower() == "video")

    global fps
    global frame_width
    global frame_height

    # If video mode on
    if is_video:
        # Get video duration
        video_second = 8
        MAX_VIDEO_SECONDS = 120

        # if video second entered
        if len(context.args) > 1:
            try:
                video_second = int(context.args[1].strip())

                # Video second should be 0 to 120
                if not 0 < video_second <= MAX_VIDEO_SECONDS:
                    return await update.message.reply_text(
                        f"Duration must be between 1 and {MAX_VIDEO_SECONDS} seconds."
                    )

            # raise when input second not a number
            except ValueError:
                return await update.message.reply_text(
                    "Invalid duration. Example: /webcam video 10"
                )

        # Video configuration
        fps = 15
        frame_width = 640
        frame_height = 480

        total_frames = video_second * fps


    # Send Recording Status
    await context.bot.send_chat_action(
        update.effective_chat.id,
        ChatAction.UPLOAD_VIDEO if is_video else ChatAction.UPLOAD_PHOTO
    )

    # Connect to Camera (first camera on system)
    cap = cv2.VideoCapture(0)

    # if camera connection failed
    if not cap.isOpened():
        cap.release()
        return await update.message.reply_text("Cannot open webcam.")

    filename = None
    out = None

    try:
        # Start Recording Video
        if is_video:
            # file name - unique based on datetime
            filename = TEMP_FOLDER / (
                f"webcam_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            )

            # Set video codec on mpp4
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")

            # Create video file
            out = cv2.VideoWriter(
                str(filename),
                fourcc,
                fps,
                (frame_width, frame_height)
            )

            # if Video creation failed
            if not out.isOpened():
                raise RuntimeError("Cannot initialize video writer.")

            # Recording Variables
            start_time = None
            last_frame = None
            next_frame = 0
            frame_interval = 1.0 / fps

            # Recording Loop
            while next_frame < total_frames:

                ret, frame = cap.read()
                timestamp = time.perf_counter()

                if not ret:
                    raise RuntimeError("Failed to capture frame.")

                # Resize Frame
                frame = cv2.resize(
                    frame,
                    (frame_width, frame_height)
                )

                # Set Recording Start Time
                if start_time is None:
                    start_time = timestamp
                    last_frame = frame.copy()

                # Calculate Frame Timestamp
                elapsed = timestamp - start_time

                if elapsed >= video_second:
                    break

                # Calculate Target Frame Index
                target_frame = min(
                    int(elapsed * fps),
                    total_frames - 1
                )

                # Fill Missing Frames
                while next_frame < target_frame:
                    out.write(last_frame)
                    next_frame += 1

                # Write Current Frame
                if next_frame == target_frame:
                    out.write(frame)
                    last_frame = frame.copy()
                    next_frame += 1

            # Fill Remaining Frames
            while next_frame < total_frames:
                out.write(last_frame)
                next_frame += 1

            # Release Video Writer
            out.release()
            out = None

            # Release Camera
            cap.release()

            # Send Video to Telegram
            with open(filename, "rb") as f:
                await update.message.reply_video(
                    video=f,
                    caption=f"Webcam video ({video_second}s)"
                )

        # Taking Picture
        else:
            ret, frame = cap.read()

            if not ret:
                raise RuntimeError("Failed to capture image.")

            _, buffer = cv2.imencode(".jpg", frame)

            bio = io.BytesIO(buffer)
            bio.name = "webcam.jpg"

            await update.message.reply_photo(
                photo=bio,
                caption="Webcam photo"
            )

    except Exception as e:
        await update.message.reply_text(
            f"Error: {html.escape(str(e))}"
        )

    finally:
        # Release Video Writer
        if out is not None:
            out.release()

        # Release Camera
        cap.release()

        # Delete Temporary Video
        if filename is not None:
            filename.unlink(missing_ok=True)

        # Remove TEMP_FOLDER if is empty
        if TEMP_FOLDER.exists() and not any(TEMP_FOLDER.iterdir()):
            TEMP_FOLDER.rmdir()

# /webcam - Original V1 version
async def webcam_v1(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    # Create temp directory if not exist
    TEMP_FOLDER.mkdir(exist_ok=True)

    # Check Video mode or Picture Mode
    is_video = bool(context.args and context.args[0].lower() == "video")

    # Get video duration
    video_second = 8
    MAX_VIDEO_SECONDS = 120

    # Validate video_second
    if is_video and len(context.args) > 1:
        try:
            video_second = int(context.args[1].strip())

            # video_second should be greater than zero
            if video_second <= 0:
                return await update.message.reply_text(
                    "Duration must be greater than zero."
                )

            # video_second should be lower than MAX_VIDEO_SECONDS
            if video_second > MAX_VIDEO_SECONDS:
                return await update.message.reply_text(
                    f"Maximum recording duration is {MAX_VIDEO_SECONDS} seconds."
                )

        except ValueError:
            return await update.message.reply_text(
                "Invalid duration. Example: /webcam video 10"
            )

    # Send Recording Status
    await context.bot.send_chat_action(
        update.effective_chat.id,
        ChatAction.UPLOAD_VIDEO if is_video else ChatAction.UPLOAD_PHOTO
    )

    # Connect to Camera
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        cap.release()
        return await update.message.reply_text("Cannot open webcam.")

    try:
        # Start Recording Video
        if is_video:
            # Create a Video File
            filename = TEMP_FOLDER / f"webcam_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")

            # Video Specification
            out = cv2.VideoWriter(str(filename), fourcc, 30.0, (640, 480))

            if not out.isOpened():
                out.release()
                return await update.message.reply_text(
                    "Cannot initialize video writer."
                )

            try:
                # Recording Loop
                start = time.time()

                while time.time() - start < video_second:
                    ret, frame = cap.read()

                    if ret:
                        out.write(frame)
                    else:
                        break
            finally:
                # Release Video Writer
                out.release()

            # Release Camera
            cap.release()

            # Save Video and Send to Telegram
            with open(filename, "rb") as f:
                await update.message.reply_video(
                    video=f,
                    caption=f"Webcam video ({video_second}s)"
                )

            # Remove temporary video file
            filename.unlink(missing_ok=True)

        # Taking Picture
        else:
            # Read a frame from webcam
            ret, frame = cap.read()
            cap.release()

            if not ret:
                return await update.message.reply_text("Failed to capture image.")

            # Write frame to a buffer in memory
            _, buffer = cv2.imencode(".jpg", frame)
            bio = io.BytesIO(buffer)
            bio.name = "webcam.jpg"

            await update.message.reply_photo(
                photo=bio,
                caption="Webcam photo"
            )

    except Exception as e:
        await update.message.reply_text(f"Error: {html.escape(str(e))}")

    finally:
        # Remove TEMP_FOLDER if is empty
        if TEMP_FOLDER.exists() and not any(TEMP_FOLDER.iterdir()):
            TEMP_FOLDER.rmdir()
        cap.release()


# ==================== MICROPHONE ====================
# /mic on => Start microphone Recording
# /mic off => Stop microphone Recording
def _mic_record_worker(stop_event: threading.Event, ready_event: threading.Event, error_queue: queue.Queue,
                       filename: Path, max_duration: int, ffmpeg_path, loop, bot, chat_id):
    CHUNK = 1024
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    RATE = 44100

    p = None
    stream = None
    process = None

    try:
        # Open Microphone
        p = pyaudio.PyAudio()
        stream = p.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK
        )

        # Start FFmpeg with Opus Encoder
        process = subprocess.Popen(
            [
                str(ffmpeg_path),
                "-y",
                "-loglevel", "error",
                "-f", "s16le",
                "-ar", str(RATE),
                "-ac", str(CHANNELS),
                "-i", "pipe:0",
                "-c:a", "libopus",
                "-b:a", "32k",
                "-vbr", "on",
                "-application", "voip",
                "-f", "ogg",
                str(filename)
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            bufsize=0
        )

        # Notify Main Thread that Recording is Ready
        ready_event.set()

        start_time = time.monotonic()

        # Record and Write Audio Directly to FFmpeg
        while (
            not stop_event.is_set()
            and time.monotonic() - start_time < max_duration
        ):
            data = stream.read(
                CHUNK,
                exception_on_overflow=False
            )
            process.stdin.write(data)

        # Send 'use /mic off' on 60 minute recording
        if not stop_event.is_set():
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(
                    bot.send_message(
                        chat_id=chat_id,
                        text="60-minute limit reached. Use '/mic off' to receive your recording."
                    )
                )
            )

    except Exception as e:
        error_queue.put(str(e))

    finally:
        # Release Microphone
        if stream is not None:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass

        if p is not None:
            p.terminate()

        # Finalize OGG/OPUS File
        if process is not None:
            try:
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
                return_code = process.wait()
                if return_code != 0:
                    error_queue.put("FFmpeg failed to encode the audio.")

            except Exception as e:
                error_queue.put(str(e))

        # Ensure Main Thread is Notified
        ready_event.set()

async def mic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update):
        return await update.message.reply_text(
            "You don't have access to this Bot."
        )

    # Create Temporary Directory
    TEMP_FOLDER.mkdir(parents=True, exist_ok=True)

    # Validate Command Arguments
    if not context.args or context.args[0].lower() not in ("on", "off"):
        return await update.message.reply_text(
            "Usage: /mic on | /mic off"
        )

    action = context.args[0].lower()

    # START RECORDING
    if action == "on":

        # Check other activa recording enable or not
        if mic_recording["active"]:
            return await update.message.reply_text("Microphone is already recording.")

        # Create uique temp file name
        filename = TEMP_FOLDER / (f"mic_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.ogg")

        stop_event = threading.Event()
        ready_event = threading.Event()
        error_queue = queue.Queue()

        # Variables for Send `/mic off` message on 60 minute
        loop = asyncio.get_running_loop()
        chat_id = update.effective_chat.id

        # Create Thread
        t = threading.Thread(
            target=_mic_record_worker,
            args=(
                stop_event,
                ready_event,
                error_queue,
                filename,
                MAX_MIC_DURATION,
                FFMPEG_PATH
            ),
            daemon=True
        )

        # Store Recording State
        mic_recording.update({
            "active": False,
            "thread": t,
            "file": filename,
            "stop_event": stop_event,
            "ready_event": ready_event,
            "errors": error_queue
        })

        t.start()

        # Wait for Microphone and FFmpeg Initialization
        await asyncio.to_thread(ready_event.wait, 10)

        if not ready_event.is_set():
            stop_event.set()
            await asyncio.to_thread(t.join)

            filename.unlink(missing_ok=True)

            mic_recording.update({
                "active": False,
                "thread": None,
                "file": None,
                "stop_event": None,
                "ready_event": None,
                "errors": None
            })

            return await update.message.reply_text(
                "Error: Microphone initialization timed out."
            )

        # Check Worker Errors
        try:
            error = error_queue.get_nowait()
        except queue.Empty:
            error = None

        if error:
            filename.unlink(missing_ok=True)

            mic_recording.update({
                "active": False,
                "thread": None,
                "file": None,
                "stop_event": None,
                "ready_event": None,
                "errors": None
            })

            return await update.message.reply_text(
                f"Error: {html.escape(error)}"
            )

        mic_recording["active"] = True

        await update.message.reply_text(
            "<b>Microphone recording started.</b>\n"
            "Use <code>/mic off</code> to stop.",
            parse_mode="HTML"
        )

    # STOP RECORDING
    else:
        if not mic_recording["active"]:
            return await update.message.reply_text(
                "No active microphone recording."
            )

        # Get Recording State
        thread = mic_recording["thread"]
        filename = mic_recording["file"]
        stop_event = mic_recording["stop_event"]
        error_queue = mic_recording["errors"]

        # Stop Recording
        stop_event.set()
        await asyncio.to_thread(thread.join)

        try:
            # Check Worker Errors
            try:
                error = error_queue.get_nowait()
            except queue.Empty:
                error = None

            if error:
                raise RuntimeError(error)

            if not filename.exists() or filename.stat().st_size == 0:
                raise RuntimeError("Recording file was not created.")

            # Send Status to Telegram
            await context.bot.send_chat_action(update.effective_chat.id, ChatAction.UPLOAD_VOICE)

            with open(filename, "rb") as f:
                await update.message.reply_voice(voice=f, caption="Microphone recording")

        except Exception as e:
            await update.message.reply_text(f"Error: {html.escape(str(e))}")

        finally:
            # Delete Temporary Recording File
            filename.unlink(missing_ok=True)

            if TEMP_FOLDER.exists() and not any(TEMP_FOLDER.iterdir()):
                TEMP_FOLDER.rmdir()

            # Reset Recording State
            mic_recording.update({
                "active": False,
                "thread": None,
                "file": None,
                "stop_event": None,
                "ready_event": None,
                "errors": None
            })

# =============== Helper Functions for sysinfo & netinfo ================
def _bytes_to_gb(bytes_val: int) -> float:
    """Convert bytes to gigabytes with two decimal places."""
    return round(bytes_val / (1024**3), 2)

def _format_uptime(seconds: float) -> str:
    """Format uptime as days, hours, and minutes."""
    days = int(seconds // 86400)
    hours = int((seconds % 86400) // 3600)
    minutes = int((seconds % 3600) // 60)
    return f"{days} days, {hours} hours, {minutes} minutes"

async def _send_long_message(update: Update, text: str) -> None:
    """ Send a long message in chunks (Telegram's 4096-char limit)."""
    max_len = 4000
    for i in range(0, len(text), max_len):
        await update.message.reply_text(text[i:i + max_len])

# ==================== System Info - /sysinfo ====================
async def sysinfo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ Collect and Send System & Hardware Information. """
    try:
        # OS information
        uname = platform.uname()
        boot_time = datetime.fromtimestamp(psutil.boot_time())
        uptime_seconds = (datetime.now() - boot_time).total_seconds()

        # CPU information
        cpu_freq = psutil.cpu_freq()
        cpu_percent = psutil.cpu_percent(interval=1)  # 1-second sampling

        # Memory information
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()

        # Disk information
        disk = psutil.disk_usage('/')

        lines = [
            "🖥️ **System Information**",
            "",
            f"**OS:** {uname.system} {uname.release}",
            f"**Version:** {uname.version}",
            f"**Architecture:** {uname.machine}",
            f"**Hostname:** {uname.node}",
            "",
            f"**Boot Time:** {boot_time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"**Uptime:** {_format_uptime(uptime_seconds)}",
            "",
            "⚙️ **CPU**",
            f"**Logical Cores:** {psutil.cpu_count(logical=True)}",
            f"**Physical Cores:** {psutil.cpu_count(logical=False)}",
            f"**Current Frequency:** {cpu_freq.current:.0f} MHz" if cpu_freq else "**Frequency:** Unknown",
            f"**CPU Usage:** {cpu_percent}%",
            "",
            "🧠 **Memory (RAM)**",
            f"**Total:** {_bytes_to_gb(mem.total)} GB",
            f"**Used:** {_bytes_to_gb(mem.used)} GB ({mem.percent}%)",
            f"**Available:** {_bytes_to_gb(mem.available)} GB",
            "",
            "💾 **Swap**",
            f"**Total:** {_bytes_to_gb(swap.total)} GB",
            f"**Used:** {_bytes_to_gb(swap.used)} GB ({swap.percent}%)",
            "",
            "💿 **Disk (root /)**",
            f"**Total:** {_bytes_to_gb(disk.total)} GB",
            f"**Used:** {_bytes_to_gb(disk.used)} GB ({disk.percent}%)",
            f"**Free:** {_bytes_to_gb(disk.free)} GB",
        ]

        await _send_long_message(update, "\n".join(lines))
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to retrieve system information:\n`{e}`")


# ==================== Net Info - /netinfo ====================
async def netinfo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """ Collect and send network information. """
    try:
        lines = ["🌐 **Network Information**", ""]

        # Addresses per interface
        if_addrs = psutil.net_if_addrs()
        for iface_name, addrs in if_addrs.items():
            lines.append(f"**Interface: {iface_name}**")
            for addr in addrs:
                # Only show IPv4 and MAC for readability
                if addr.family.name == 'AF_INET':
                    lines.append(f"  • IPv4: {addr.address}")
                elif addr.family.name == 'AF_LINK':
                    lines.append(f"  • MAC: {addr.address}")
            lines.append("")

        # Interface status
        if_stats = psutil.net_if_stats()
        lines.append("📊 **Interface Status**")
        for iface_name, stats in if_stats.items():
            status = "✅ Up" if stats.isup else "❌ Down"
            lines.append(f"  • {iface_name}: {status} | Speed: {stats.speed} Mbps | MTU: {stats.mtu}")
        lines.append("")

        # Traffic statistics per interface
        io_counters = psutil.net_io_counters(pernic=True)
        lines.append("📈 **Traffic Statistics**")
        for iface_name, io in io_counters.items():
            lines.append(
                f"  • {iface_name}: "
                f"Sent {_bytes_to_gb(io.bytes_sent)} GB / "
                f"Received {_bytes_to_gb(io.bytes_recv)} GB"
            )

        await _send_long_message(update, "\n".join(lines))
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to retrieve network information:\n`{e}`")

# --- Bind for User Normal Messages (none of available commands)
async def non_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return
    await update.message.reply_text("Command not Available, See /help for Available Commands.")

# --- Error Handling for Telegram Bot
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    print(f"Update {update} caused error {context.error}")

# Section 2: Connect to Telegram Bot, Register Commands
def main():

    # USER_ID = getenv("TELEGRAM_USER_ID")

    # Build a Telegram Bot - Without Proxy
    # application = ApplicationBuilder().token(BOT_TOKEN).build()

    # Build a Telegram Bot - Proxy
    # *** NEW: Configure proxy if PROXY_URL is set and not empty ***
    builder = ApplicationBuilder().token(BOT_TOKEN)

    if PROXY_URL and PROXY_URL.strip():
        print(f"🔌 Using proxy: {PROXY_URL}")
        # Create request objects with proxy for both sending and receiving updates
        request = HTTPXRequest(proxy=PROXY_URL)
        get_updates_request = HTTPXRequest(proxy=PROXY_URL)
        builder.request(request).get_updates_request(get_updates_request)
    else:
        print("🌐 No proxy configured. Using direct connection.")

    # Build the application
    application = builder.build()


    # Register Commands
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("echo", echo))
    application.add_handler(CommandHandler("clipboard", get_clipboard))
    application.add_handler(CommandHandler("cmd", run_system_command))
    application.add_handler(CommandHandler("screenshot_primary", screenshot_primary))
    application.add_handler(CommandHandler("screenshot", screenshot))
    application.add_handler(CommandHandler("wallpaper", wallpaper))
    application.add_handler(CommandHandler("webcam", webcam))
    application.add_handler(CommandHandler("webcam2", webcam_v1))
    application.add_handler(CommandHandler("mic", mic))
    application.add_handler(CommandHandler("sysinfo", sysinfo_command))
    application.add_handler(CommandHandler("netinfo", netinfo_command))

    # Response Non-Command Messages
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, non_cmd))

    application.add_error_handler(error_handler)

    # Run Polling(Bot)
    application.run_polling()

if __name__ == "__main__":
    try:
        print("Telegram Bot Running...")
        print(f"Platform: {platform.system()}")
        print(f"Access for: {ALLOWED_USER_IDS}")
        main()
    except KeyboardInterrupt:
        print("\nBye 🥷👋. Closing Telegram Bot...")

