import asyncio
import glob
import os

import discord
from discord import app_commands
from discord.ext import commands

import config
import memstore
import storage
from keep_alive import keep_alive

BLOCKED = "🚫 You are blacklisted from interacting with GalacBot."


class Tree(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if str(interaction.user.id) in interaction.client.blacklist:
            await interaction.response.send_message(BLOCKED, ephemeral=True)
            return False
        return True


class GalacBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(
            command_prefix="!",
            intents=intents,
            tree_cls=Tree,
            # The AI can never mass-ping, whatever someone talks it into.
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
        )
        self.blacklist = storage.load("blacklist.json")
        memstore.store.load()

    async def setup_hook(self):
        for path in sorted(glob.glob("command*.py")):
            name = path[:-3]
            try:
                await self.load_extension(name)
                print(f"✅ Loaded module: {name}")
            except Exception as e:
                print(f"❌ Failed to load module {name}: {e}")
        await self.tree.sync()


bot = GalacBot()


def _roles(guild):
    return (guild.get_role(config.VERIFIED_ROLE_ID), guild.get_role(config.UNVERIFIED_ROLE_ID),
            guild.get_role(config.FANS_ROLE_ID))


async def sync_roles(member: discord.Member):
    """Verified members get Pebble and lose Unverified."""
    verified, unverified, fans = _roles(member.guild)
    if not verified or verified not in member.roles:
        return
    try:
        if unverified and unverified in member.roles:
            await member.remove_roles(unverified, reason="Verified")
        if fans and fans not in member.roles:
            await member.add_roles(fans, reason="Verified")
        memstore.store.add_log("roles", user_id=member.id, user=member.name, change="verified: +Pebble, -Unverified")
    except discord.HTTPException as e:
        print(f"⚠️ Couldn't update roles for {member}: {e} (is my role above Verified, Unverified and Pebble?)")


@bot.event
async def on_ready():
    print(f"✅ Bot is online as {bot.user}")
    for guild in bot.guilds:
        verified, unverified, fans = _roles(guild)
        if not (verified and unverified and fans):
            continue
        for member in verified.members:
            if unverified in member.roles or fans not in member.roles:
                await sync_roles(member)


@bot.event
async def on_member_join(member: discord.Member):
    verified, unverified, _ = _roles(member.guild)
    if not (verified and unverified) or member.bot:
        return
    try:
        await member.add_roles(unverified, reason="New member")
        memstore.store.add_log("roles", user_id=member.id, user=member.name, change="joined: +Unverified")
    except discord.HTTPException as e:
        print(f"⚠️ Couldn't give Unverified to {member}: {e}")


@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    verified, unverified, fans = _roles(after.guild)
    if not verified:
        return
    had, has = verified in before.roles, verified in after.roles
    if has and not had:
        await sync_roles(after)
    elif had and not has:
        try:
            if fans and fans in after.roles:
                await after.remove_roles(fans, reason="No longer verified")
            if unverified and unverified not in after.roles:
                await after.add_roles(unverified, reason="No longer verified")
            memstore.store.add_log("roles", user_id=after.id, user=after.name, change="lost verified: -Pebble, +Unverified")
        except discord.HTTPException as e:
            print(f"⚠️ Couldn't update roles for {after}: {e}")


@bot.tree.command(name="giverole", description="Give a role to a user.")
@app_commands.describe(member="Who gets the role", role="The role to give")
@app_commands.guild_only()
async def giverole(interaction: discord.Interaction, member: discord.Member, role: discord.Role):
    if interaction.user.id not in config.ROLE_GIVER_IDS:
        await interaction.response.send_message("🚫 You don't have permission to use this command.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        await member.add_roles(role)
        result = f"✅ Gave '{role.name}' to {member.mention}!"
    except discord.Forbidden:
        result = "⚠️ I don't have permission to assign that role."
    except discord.HTTPException as e:
        print(f"giverole failed: {e}")
        result = "❌ Discord rejected that. Check the logs."
    await interaction.followup.send(result, ephemeral=True)


if __name__ == "__main__":
    keep_alive()
    if os.getenv("KOYEB_APP_NAME") and not config.GITHUB_TOKEN:
        print("⚠️ No GITHUB_TOKEN: memory and blacklist will be wiped on every Koyeb redeploy.")
    bot.run(config.DISCORD_TOKEN)
