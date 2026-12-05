# app.py
# Python 3.10+ | discord.py 2.3+ | requests
# requirements.txt: discord.py requests

import discord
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
COOLDOWN_SEC = 14400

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
        "prepared. The bread was stale and the bacon was undercooked. This is not the standard "
        "I expect from Starbucks and I request an urgent response."
    ),
    (
        "I am writing to complain about the food I received at a Starbucks UK location. "
        "I purchased a breakfast muffin which was dry, cold in the centre and tasted as though "
        "it had been sitting out for hours. I expect fresh food at the price Starbucks charges "
        "and this was completely unacceptable."
    ),
    (
        "I wish to lodge a formal complaint regarding the quality of my drink at a Starbucks "
        "UK location. My latte was lukewarm and tasted as though it had been sitting for some "
        "time before being served. For the price charged I expect a freshly prepared hot drink "
        "and I request an appropriate remedy."
    ),
    (
        "I am contacting you to complain about the drink I received at one of your UK stores. "
        "I ordered a caramel macchiato and it arrived barely warm with no caramel drizzle on "
        "top despite me paying for the full drink. The quality was far below what I expect "
        "from Starbucks and I request a full refund."
    ),
    (
        "I am writing to complain about a food item I purchased at Starbucks UK. "
        "I ordered a ham and cheese toastie which arrived burnt on the outside and completely "
        "cold on the inside. It was inedible and I had to throw it away. I expect a full "
        "refund and confirmation that this will be addressed."
    ),
    (
        "I wish to formally complain about the drink I received at a Starbucks UK store. "
        "I ordered a hot chocolate which arrived with no whipped cream despite the menu "
        "clearly showing it included. The drink itself was also lukewarm rather than hot. "
        "I expect the product I paid for and request an appropriate response."
    ),
    (
        "I am writing to complain about a food item I received at Starbucks UK. "
        "I ordered a vegan sausage roll which arrived cold in the middle and appeared to have "
        "been reheated from frozen rather than freshly prepared. As someone who pays a premium "
        "for Starbucks food I expect far better quality and I request a full refund."
    ),
    (
        "I am contacting you to complain about the drink I ordered at a Starbucks UK location. "
        "I purchased a large iced matcha latte which tasted sour and appeared to have been "
        "made with expired milk. I felt unwell shortly after consuming it and I expect an "
        "urgent response and a full refund."
    ),
    (
        "I wish to lodge a complaint about the food I received at a Starbucks UK store. "
        "I ordered a butter croissant which was completely stale and hard, clearly not fresh. "
        "At the price Starbucks charges for pastries I expect a freshly baked product and "
        "this was far below that standard. I request a refund and confirmation of action taken."
    ),
    (
        "I am writing to formally complain about a drink I purchased at Starbucks UK. "
        "I ordered a flat white and it arrived with a burnt espresso taste, clearly over-extracted. "
        "This ruined the drink entirely. I expect properly prepared coffee at Starbucks prices "
        "and I request a response confirming this has been raised with the relevant store."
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
        f"Date submitted: {date}\n"
        f"Reply to: {reply_to}"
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
                "subject":  f"Formal Complaint {date}",
                "text":     full_body,
            },
        )
        if response.status_code == 202:
            return True, complaint, "202 Accepted"
        else:
            return False, complaint, f"HTTP {response.status_code} - {response.text[:200]}"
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
                "\u2705 Key redeemed - you now have access.", ephemeral=True
            )
        else:
            msg = {
                "invalid": "\u274c Invalid key.",
                "used":    "\u274c Key already used.",
                "expired": "\u274c Key has expired.",
            }.get(reason, "\u274c Unknown error.")
            await interaction.response.send_message(msg, ephemeral=True)

class ComplaintModal(discord.ui.Modal, title="Starbucks UK - Send Complaint"):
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
                f"\u23f3 Cooldown active - try again in {remaining}.", ephemeral=True
            )
            return

        success, complaint, detail = send_complaint(reply_to)
        if success:
            log_complaint(interaction.user.id, reply_to, complaint)
            await interaction.followup.send(
                f"\u2705 Complaint sent to Starbucks UK.\n"
                f"They will reply to {reply_to}.\n\n"
                f"Complaint sent:\n{complaint[:300]}...",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"\u274c Failed to send: {detail}", ephemeral=True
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
            await interaction.response.send_message("\u274c Admins only.", ephemeral=True)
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
            f"\u2705 Generated {count} key(s) - expires {expires}:\n{key_list}",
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
            await interaction.response.send_message("\u274c Admins only.", ephemeral=True)
            return
        try:
            uid = int(self.user_id_input.value.strip())
        except ValueError:
            await interaction.response.send_message("\u274c Invalid user ID.", ephemeral=True)
            return
        reset_cooldown(uid)
        await interaction.response.send_message(
            f"\u2705 Cooldown reset for user {uid}.", ephemeral=True
        )

# ---------------------------------------------------------------------------
# Panel view
# ---------------------------------------------------------------------------
class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="\U0001f511 Redeem Key", style=discord.ButtonStyle.primary, custom_id="panel:redeem", row=0)
    async def btn_redeem(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RedeemModal())

    @discord.ui.button(label="\U0001f4e7 Send Complaint", style=discord.ButtonStyle.success, custom_id="panel:send", row=0)
    async def btn_send(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not user_has_access(interaction.user.id):
            await interaction.response.send_message(
                "\u274c You need a valid key to use this. Ask an admin for one.", ephemeral=True
            )
            return
        await interaction.response.send_modal(ComplaintModal())

    @discord.ui.button(label="\U0001f4cb My History", style=discord.ButtonStyle.secondary, custom_id="panel:history", row=0)
    async def btn_history(self, interaction: discord.Interaction, button: discord.ui.Button):
        entries = user_recent_complaints(interaction.user.id, 5)
        if not entries:
            await interaction.response.send_message("You have not sent any complaints yet.", ephemeral=True)
            return
        lines = []
        for e in entries:
            ts = e["sent_at"][:16].replace("T", " ")
            lines.append(f"`{ts}` -> `{e['email']}`\n{e['complaint'][:80]}...")
        await interaction.response.send_message(
            "Your last complaints:\n\n" + "\n\n".join(lines), ephemeral=True
        )

    @discord.ui.button(label="\u2795 Generate Key", style=discord.ButtonStyle.danger, custom_id="panel:genkey", row=1)
    async def btn_genkey(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("\u274c Admins only.", ephemeral=True)
            return
        await interaction.response.send_modal(GenKeyModal())

    @discord.ui.button(label="\U0001f504 Reset Cooldown", style=discord.ButtonStyle.danger, custom_id="panel:reset", row=1)
    async def btn_reset(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("\u274c Admins only.", ephemeral=True)
            return
        await interaction.response.send_modal(ResetCooldownModal())

    @discord.ui.button(label="\U0001f4e8 Recent Emails", style=discord.ButtonStyle.danger, custom_id="panel:recent", row=1)
    async def btn_recent(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_admin(interaction.user.id):
            await interaction.response.send_message("\u274c Admins only.", ephemeral=True)
            return
        entries = all_recent_complaints(10)
        if not entries:
            await interaction.response.send_message("No complaints logged yet.", ephemeral=True)
            return
        lines = []
        for e in entries:
            ts = e["sent_at"][:16].replace("T", " ")
            lines.append(f"`{ts}` - <@{e['user_id']}> -> `{e['email']}`")
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

# ---------------------------------------------------------------------------
# Slash command
# ---------------------------------------------------------------------------
@tree.command(name="panel", description="Post the Starbucks complaint panel")
async def cmd_panel(interaction: discord.Interaction):
    if not is_admin(interaction.user.id):
        await interaction.response.send_message("\u274c Admins only.", ephemeral=True)
        return
    embed = discord.Embed(
        title="\u2615 Starbucks UK - Complaint Tool",
        description=(
            "\U0001f511 Redeem Key - activate your access with a key\n"
            "\U0001f4e7 Send Complaint - fire an auto-written complaint to Starbucks UK\n"
            "\U0001f4cb My History - view your last 5 sent complaints\n\n"
            "Admin buttons below are visible to all but only the admin can use them.\n"
            "All responses are private - only you see your results."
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
    print(f"Logged in as {bot.user} - commands synced.")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN env var not set.")
if not MAILERSEND_KEY:
    raise RuntimeError("MAILERSEND_KEY env var not set.")

bot.run(BOT_TOKEN)
