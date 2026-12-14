# For Security & Dotenv
from dotenv import load_dotenv
from os import getenv
from json import loads

# For Run System Commands
from subprocess import run, getoutput, TimeoutExpired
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

# For System info & Net Info + OS Detection
import platform

# Load Variables from .env
load_dotenv()
# get token from .env
BOT_TOKEN = getenv("TELEGRAM_TOKEN")
BOT_TOKEN = str(BOT_TOKEN)

# get Allowed User IDS from .env & convert it to array
# Read String and Convert it to List
allowed_ids_str = getenv("ALLOWED_USER_IDS", "[]") # Define default value
ALLOWED_USER_IDS = set(loads(allowed_ids_str))

# Max Message for Chunking
MAX_MESSAGE_LENGTH = 4000

# Security Function to Check Allowed Users
def is_authorized(update: Update) -> bool:
    # Users , Users from Group or Channel, Clickable
    user = update.effective_user
    # for bot which do not have USER ID
    if user is None:
        return False

    # Check USER ID in the ALLOWED_USER_IDS or not
    # if define = True | if not define = False
    return user.id in ALLOWED_USER_IDS


# Section 1: Commands Functions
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

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return
    await update.message.reply_text('Available commands: /start, /help, /clipboard ,/echo')

async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return
    echo_text = update.message.text
    echo_text = echo_text.split("/echo")
    await update.message.reply_text(echo_text[1])

async def non_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    await update.message.reply_text("Command not Available, See /help for Available Commands.")

async def clpboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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

async def run_system_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("⛔ You don't not Access to this Bot.")
        return

    command = " ".join(context.args).strip()

    try:
        if platform.system() == "Windows":
            output = run(["powershell.exe", "-NoProfile", "-command", command],
                         text=True,
                         capture_output=True,
                         timeout=60,
                         encoding="utf-8",
                         errors="replace")
        else:
            output = run(command,
                         shell=True,
                         text=True,
                         capture_output=True,
                         timeout=60,
                         encoding="utf-8",
                         errors="replace")

        result = ""
        if output.stdout:
            result += output.stdout
            await update.message.reply_text(result)

        elif output.stderr:
            result += "\n[ERROR]\n" + output.stderrlo
            await update.message.reply_text(result)

        elif output.stdout.strip():
            result = "Command Execute Successfully but Result is Empty."
            await update.message.reply_text(result)

    except TimeoutExpired:
        await update.message.reply_text("[ERROR] Command timed out after 60 seconds.")

    except Exception as e:
        await update.message.reply_text(f"[ERROR]\n {e}")


    #print(context.args)
    #command = " ".join(context.args).strip()
    #print(command)
    #user_cmd = update.message.text
    #user_cmd = str(user_cmd).split("/cmd")
    # output = run(["powershell", "-NoProfile", "-command", command],
    #                   capture_output=True,
    #                   text=True,
    #                   errors="replace")
    #await context.bot.send_chat_action(ChatAction.TYPING)
    #status = await update.message.reply_text(f"Executing...\n<code>{html.escape(command)}</code>", parse_mode="HTML")
    # if output.returncode == 0:
    #     await update.message.reply_text(f"Command Response:\n {output.stdout}")
    # else:
    #     await update.message.reply_text(f"Error:\n {output.stderr}")


# Section 2: Connect to Telegram Bot, Register Commands
def main():

    # USER_ID = getenv("TELEGRAM_USER_ID")

    # Connect Python Script to Telegram Bot
    application = ApplicationBuilder().token(BOT_TOKEN).build()

    # Register Commands
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("echo", echo))
    application.add_handler(CommandHandler("clipboard", clpboard))
    application.add_handler(CommandHandler("cmd", run_system_command))

    # Response Non-Command Messages
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, non_cmd))

    # Run Polling(Bot)
    application.run_polling()

if __name__ == "__main__":
    try:
        print("Telegram Bot Running...")
        print(f"OS {platform.system()}")
        print(f"Allow Access for: {ALLOWED_USER_IDS}")
        main()
    except KeyboardInterrupt:
        print("Bye 👋🥷. Telegram Bot Closing..")

