import asyncio
import glob
import os

import discord
from discord import app_commands
from discord.ext import commands

import config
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


async def sync_roles(member: discord.Member):
    verified, unverified, fans = (
        discord.utils.get(member.guild.roles, name=n)
        for n in (config.VERIFIED_ROLE, config.UNVERIFIED_ROLE, config.FANS_ROLE)
    )
    if not (verified and unverified and fans):
        return
    try:
        if verified in member.roles:
            if unverified in member.roles:
                await member.remove_roles(unverified)
            if fans not in member.roles:
                await member.add_roles(fans)
    except discord.HTTPException as e:
        print(f"⚠️ Couldn't update roles for {member}: {e}")


@bot.event
async def on_ready():
    print(f"✅ Bot is online as {bot.user}")
    for guild in bot.guilds:
        for member in guild.members:
            await sync_roles(member)


@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    had = any(r.name == config.VERIFIED_ROLE for r in before.roles)
    has = any(r.name == config.VERIFIED_ROLE for r in after.roles)
    if has and not had:
        await sync_roles(after)
    elif had and not has:
        fans = discord.utils.get(after.roles, name=config.FANS_ROLE)
        if fans:
            await after.remove_roles(fans)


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
