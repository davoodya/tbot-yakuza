import html

print(html.escape("<script>alert(1)</script>"))

from pathlib import Path

# ==================== GLOBAL STATE ====================
DOWNLOAD_FOLDER = Path("received_files")
print(DOWNLOAD_FOLDER)
#DOWNLOAD_FOLDER.mkdir(exist_ok=True)
TEMP_FOLDER = Path("temp_files")
print(TEMP_FOLDER)
TEMP_FOLDER.mkdir(exist_ok=True)