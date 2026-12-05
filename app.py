# main.py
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
MAILERSEND_KEY = os.getenv("mlsn.629bbe00ab250939b295d1432e2259cc4e49e50b9d0bad066d4a2343dfb66a3d")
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
        "I ordered a bacon sandwich which arrived completely cold and was clearly not freshly "
        "prepared. When I raised this with the member of staff at the counter I was met with "
        "indifference and no offer of a replacement or refund. This is not the standard I "
        "expect from Starbucks and I request an urgent response."
    ),
    (
        "I wish to lodge a formal complaint regarding the quality of coffee I received at a "
        "Starbucks UK location. My latte was lukewarm and tasted as though it had been sitting "
        "for some time before being served. Staff dismissed my concern when I raised it. "
        "I expect a full response and appropriate remedy."
    ),
    (
        "I am contacting you to complain about an unacceptable experience at one of your UK "
        "stores. The queue took over 25 minutes despite only a small number of customers being "
        "present. No explanation or apology was offered by staff. This level of service is "
        "completely unacceptable and I expect this to be escalated to management."
    ),
    (
        "I am writing to report a billing issue following my recent visit to Starbucks UK. "
        "I was charged twice for the same order and despite raising this in store was told "
        "nothing could be done. I expect a full refund and confirmation of corrective action "
        "taken as a matter of urgency."
    ),
    (
        "I wish to formally complain about the hygiene standards I observed at a Starbucks UK "
        "store during my recent visit. Tables were left dirty, the floor was not clean and the "
        "customer toilet had no soap or paper towels. I expect this to be reported to the "
        "relevant store manager and regional team immediately."
    ),
    (
        "I am contacting you regarding a problem with my Starbucks rewards. I scanned my app "
        "at the point of purchase and my stars were not applied. When I raised this with staff "
        "I was told there was nothing they could do. I expect my missing rewards to be applied "
        "and a response confirming this within a reasonable timeframe."
    ),
    (
        "I would like to formally complain about an order I received at a Starbucks UK location. "
        "I ordered a vegan item and was given a standard non-vegan alternative without being "
        "informed. As someone with dietary requirements this is a serious matter and I expect "
        "a full explanation and assurance this will not happen again."
    ),
    (
        "I am writing to complain about the behaviour of a staff member at a Starbucks UK store. "
        "I was spoken to in a dismissive and rude manner when I politely raised an issue with "
        "my order. This is completely unacceptable and I expect confirmation that this has been "
        "raised with the relevant store manager."
    ),
]

# ---------------------------------------------------------------------------
# Key helpers
# ---------------------------------------------------------------------------
def generate_key():
    return "SB-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=16))

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

def user_has_access(user_id: int) -> bool:
    if is_admin(user_id):
        return True
    keys = load_json(KEYS_FILE)
    for v in keys.values():
        if not v["used"] or v["redeemed_by"] != user_id:
            continue
        expires = v.get("expires_at")
        if expires and datetime.now() > datetime.fromisoformat(expires):
            continue
        return True
    return False

def redeem_key(key: str, user_id: int) -> tuple[bool, str]:
    keys = load_json(KEYS_FILE)
    if key not in keys:
        return False, "invalid"
    k = keys[key]
    if k["used"]:
        return False, "used"
    expires = k.get("expires_at")
    if expires and datetime.now() > datetime.fromisoformat(expires):
        return False, "expired"
    k["used"]        = True
    k["redeemed_by"] = user_id
    k["redeemed_at"] = datetime.now().isoformat()
    save_json(KEYS_FILE, keys)
    return True, "ok"

def create_key() -> str:
    key  = generate_key()
    keys = load_json(KEYS_FILE)
    keys[key] = {
        "used":        False,
        "redeemed_by": None,
        "redeemed_at": None,
        "expires_at":  (datetime.now() + timedelta(days=30)).isoformat(),
    }
    save_json(KEYS_FILE, keys)
    return key

# ---------------------------------------------------------------------------
# Cooldown helpers
# ---------------------------------------------------------------------------
def on_cooldown(user_id: int) -> tuple[bool, str]:
    history = load_json(HISTORY_FILE)
    uid     = str(user_id)
    if uid not in history or not history[uid]:
        return False, ""
    last_dt = datetime.fromisoformat(history[uid][-1]["sent_at"])
    diff    = (datetime.now() - last_dt).total_seconds()
    if diff < COOLDOWN_SEC:
        rem     = COOLDOWN_SEC - diff
        hours   = int(rem // 3600)
        minutes = int((rem % 3600) // 60)
        return True, f"{hours}h {minutes}m"
    return False, ""

def reset_cooldown(user_id: int):
    history = load_json(HISTORY_FILE)
    uid     = str(user_id)
    if uid in history and history[uid]:
        history[uid].pop()
    save_json(HISTORY_FILE, history)

# ---------------------------------------------------------------------------
# History helpers
# ---------------------------------------------------------------------------
def log_complaint(user_id: int, email: str, complaint: str):
    history = load_json(HISTORY_FILE)
    uid     = str(user_id)
    if uid not in history:
        history[uid] = []
    history[uid].append({
        "user_id":   user_id,
        "email":     email,
        "complaint": complaint[:120] + "...",
        "sent_at":   datetime.now().isoformat(),
    })
    save_json(HISTORY_FILE, history)

def user_recent_complaints(user_id: int, limit: int = 5) -> list[dict]:
    history = load_json(HISTORY_FILE)
    uid     = str(user_id)
    entries = history.get(uid, [])
    return list(reversed(entries))[:limit]

def all_recent_complaints(limit: int = 10) -> list[dict]:
    history = load_json(HISTORY_FILE)
    flat = []
    for uid, entries in history.items():
        for e in entries:
            flat.append({**e, "user_id": e.get("user_id", int(uid))})
    flat.sort(key=lambda x: x["sent_at"], reverse=True)
    return flat[:limit]

# ---------------------------------------------------------------------------
# Send complaint via MailerSend
# ---------------------------------------------------------------------------
def send_complaint(reply_to: str) -> tuple[bool, str, str]:
    complaint = random.choice(COMPLAINTS)
    date      = datetime.today().strftime("%d/%m/%Y")
    full_body = (
        f"{complaint}\n\n"
        f"---\n"
        f"Date submitted : {date}\n"
        f"Reply to       : {reply_to}"
    )

    try:
        response = requests.post(
            "https://api.mailersend.com/v1/email",
            headers={
                "Authorization": f"Bearer {MAILERSEND_KEY.strip()}",
                "Content-Type":  "application/json",
            },
            json={
                "from":     {"email": FROM_EMAIL, "name": FROM_NAME},
                "to":       [{"email": TARGET_EMAIL, "name": "Starbucks UK"}],
                "reply_to": {"email": reply_to},
                "subject":  f"Formal Complaint — {date}",
                "text":     full_body,
            },
        )
        if response.status_code == 202:
            return True, complaint, "202 Accepted"
        else:
            return False, complaint, f"HTTP {response.status_code} — {response.text[:200]}"
    except Exception as e:
        return False, complaint, str(e)

# ---------------------------------------------------------------------------
# Bot setup
# ---------------------------------------------------------------------------
intents = discord.Intents.default()
bot  = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

# ---------------------------------------------------------------------------
# Modals
# ---------------------------------------------------------------------------
class RedeemModal(discord.ui.Modal, title="Redeem Access Key"):
    key = discord.ui.TextInput(
        label="Your key",
        placeholder="SB-XXXXXXXXXXXXXXXX",
        required=True,
        max_length=32,
    )
    async def on_submit(self, interaction: discord.Interaction):
        success, reason = redeem_key(self.key.value.strip(), interaction.user.id)
        if success:
            await interaction.response.send_message(
                "✅ Key redeemed — you now have access.", ephemeral=True
            )
        else:
            msg = {
                "invalid": "❌ Invalid key.",
                "used":    "❌ Key already used.",
                "expired": "❌ Key has expired.",
            }.get(reason, "❌ Unknown error.")
            await interaction.response.send_message(msg, ephemeral=True)

class ComplaintModal(discord.ui.Modal, title="Starbucks UK — Send Complaint"):
    your_email = discord.ui.TextInput(
        label="Your email (Starbucks replies here)",
        placeholder="yourname@gmail.com",
        required=True,
        max_length=254,
    )
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        reply_to = self.your_email.value.strip()

        cooling, remaining = on_cooldown(interaction.user.id)
        if cooling:
            await interaction.followup.send(
                f"⏳ Cooldown active — try again in **{remaining}**.", ephemeral=True
            )
            return

        success, complaint, detail = send_complaint(reply_to)
        if success:
            log_complaint(interaction.user.id, reply_to, complaint)
            await interaction.followup.send(
                f"✅ Complaint sent to Starbucks UK.\n"
                f"They'll reply to **{reply_to}**.\n\n"
                f"**Complaint sent:**\n>>> {complaint[:300]}...",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"❌ Failed to send: `{detail}`", ephemeral=True
            )

class GenKeyModal(discord.ui.Modal, title="Generate Access Keys"):
    count_input = discord.ui.TextInput(
        label="How many keys?",
        placeholder="1",
        required=True,
        max_length=2,
    )
    async def on_submit(self, interaction: discord.Interaction):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        try:
            count = max(1, min(int(self.count_input.value.strip()), 25))
        except ValueError:
            count = 1
        new_keys = []
        for _ in range(count):
            k = create_key()
            new_keys.append(k)
        expires  = (datetime.now() + timedelta(days=30)).strftime("%d/%m/%Y")
        key_list = "\n".join(f"`{k}`" for k in new_keys)
        await interaction.response.send_message(
            f"✅ Generated {count} key(s) — expires `{expires}`:\n{key_list}",
            ephemeral=True,
        )

class ResetCooldownModal(discord.ui.Modal, title="Reset User Cooldown"):
    user_id_input = discord.ui.TextInput(
        label="User ID to reset",
        placeholder="123456789012345678",
        required=True,
        max_length=20,
    )
    async def on_submit(self, interaction: discord.Interaction):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        try:
            uid = int(self.user_id_input.value.strip())
        except ValueError:
            await interaction.response.send_message("❌ Invalid user ID.", ephemeral=True)
            return
        reset_cooldown(uid)
        await interaction.response.send_message(
            f"✅ Cooldown reset for user `{uid}`.", ephemeral=True
        )

# ---------------------------------------------------------------------------
# Panel view
# ---------------------------------------------------------------------------
class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔑 Redeem Key", style=discord.ButtonStyle.primary, custom_id="panel:redeem", row=0)
    async def btn_redeem(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RedeemModal())

    @discord.ui.button(label="📧 Send Complaint", style=discord.ButtonStyle.success, custom_id="panel:send", row=0)
    async def btn_send(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not user_has_access(interaction.user.id):
            await interaction.response.send_message(
                "❌ You need a valid key to use this. Ask an admin for one.", ephemeral=True
            )
            return
        await interaction.response.send_modal(ComplaintModal())

    @discord.ui.button(label="📋 My History", style=discord.ButtonStyle.secondary, custom_id="panel:history", row=0)
    async def btn_history(self, interaction: discord.Interaction, button: discord.ui.Button):
        entries = user_recent_complaints(interaction.user.id, 5)
        if not entries:
            await interaction.response.send_message("You haven't sent any complaints yet.", ephemeral=True)
            return
        lines = []
        for e in entries:
            ts = e["sent_at"][:16].replace("T", " ")
            lines.append(f"`{ts}` → `{e['email']}`\n> {e['complaint'][:80]}...")
        await interaction.response.send_message(
            "**Your last complaints:**\n\n" + "\n\n".join(lines), ephemeral=True
        )

    @discord.ui.button(label="➕ Generate Key", style=discord.ButtonStyle.danger, custom_id="panel:genkey", row=1)
    async def btn_genkey(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        await interaction.response.send_modal(GenKeyModal())

    @discord.ui.button(label="🔄 Reset Cooldown", style=discord.ButtonStyle.danger, custom_id="panel:reset", row=1)
    async def btn_reset(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        await interaction.response.send_modal(ResetCooldownModal())

    @discord.ui.button(label="📨 Recent Emails", style=discord.ButtonStyle.danger, custom_id="panel:recent", row=1)
    async def btn_recent(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        entries = all_recent_complaints(10)
        if not entries:
            await interaction.response.send_message("No complaints logged yet.", ephemeral=True)
            return
        lines = []
        for e in entries:
            ts = e["sent_at"][:16].replace("T", " ")
            lines.append(f"`{ts}` — <@{e['user_id']}> → `{e['email']}`")
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

# ---------------------------------------------------------------------------
# Slash command
# ---------------------------------------------------------------------------
@tree.command(name="panel", description="Post the Starbucks complaint panel")
async def cmd_panel(interaction: discord.Interaction):
    if not is_admin(interaction.user.id):
        await interaction.response.send_message("❌ Admins only.", ephemeral=True)
        return
    embed = discord.Embed(
        title="☕ Starbucks UK — Complaint Tool",
        description=(
            "🔑 **Redeem Key** — activate your access with a key\n"
            "📧 **Send Complaint** — fire an auto-written complaint to Starbucks UK\n"
            "📋 **My History** — view your last 5 sent complaints\n"
            "\n――――――――――――――――――――――――――――\n"
            "*Admin buttons below are visible to all — only the admin can use them.*\n\n"
            "All responses are private — only you see your results."
        ),
        color=0x00704A,
    )
    embed.set_footer(text="Starbucks UK Complaint Bot")
    await interaction.response.send_message(embed=embed, view=PanelView())

# ---------------------------------------------------------------------------
# Ready
# ---------------------------------------------------------------------------
@bot.event
async def on_ready():
    bot.add_view(PanelView())
    await tree.sync()
    print(f"Logged in as {bot.user} — commands synced.")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN env var not set.")
if not MAILERSEND_KEY:
    raise RuntimeError("MAILERSEND_KEY env var not set.")

bot.run(BOT_TOKEN)
