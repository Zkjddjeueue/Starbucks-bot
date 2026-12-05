# app.py
# Python 3.10+ | discord.py 2.3+ | requests
# requirements.txt: discord.py requests

import discord
from discord import app_commands
from discord.ext import commands
import requests
import random
import string
import json
import os
from datetime import datetime, timedelta

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BOT_TOKEN      = os.getenv("BOT_TOKEN")
MAILERSEND_KEY = os.getenv("MAILERSEND_KEY")
FROM_EMAIL     = "noreply@test-3m5jgro2wymgdpyo.mlsender.net"
FROM_NAME      = os.getenv("FROM_NAME", "Complaint")
ADMIN_ID       = int(os.getenv("ADMIN_ID", "1213584764158615674"))

TARGET_EMAIL = "starbucksuk@service-now.com"
COOLDOWN_SEC = 14400  # 4 hours

KEYS_FILE    = "keys.json"
HISTORY_FILE = "history.json"

# ---------------------------------------------------------------------------
# JSON storage
# ---------------------------------------------------------------------------
def load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

# ---------------------------------------------------------------------------
# Complaint pool
# ---------------------------------------------------------------------------
COMPLAINTS = [
    (
        "I am writing to formally complain about a recent visit to one of your UK stores. "
        "I
