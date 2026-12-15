"""Blacklist commands."""
import asyncio
import json

import discord
from discord import app_commands
from discord.ext import commands

import config
import storage
from memstore import store


class Blacklist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.lock = asyncio.Lock()

    async def _owner_only(self, interaction):
        if interaction.user.id == config.OWNER_ID:
            return True
        await interaction.response.send_message("🚫 Only Bloxx can use this command.", ephemeral=True)
        return False

    async def _save(self):
        async with self.lock:
            text = json.dumps(self.bot.blacklist, indent=4)
            await asyncio.to_thread(storage.save, "blacklist.json", text)

    @app_commands.command(name="blacklist", description="Blacklist a user with a reason.")
    async def blacklist_user(self, interaction: discord.Interaction, user: discord.User, reason: str):
        if not await self._owner_only(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        reason = config.redact(reason)
        self.bot.blacklist[str(user.id)] = reason
        await self._save()
        store.add_log("blacklist", action="add", user_id=user.id, user=user.name, by=interaction.user.id, reason=reason)
        try:
            await user.send(f"You have been blacklisted from interacting with GalacBot.\nReason: {reason}")
        except discord.HTTPException:
            pass
        await interaction.followup.send(f"✅ {user.mention} has been blacklisted.", ephemeral=True)

    @app_commands.command(name="unblacklist", description="Remove a user from the blacklist.")
    async def unblacklist_user(self, interaction: discord.Interaction, user: discord.User):
        if not await self._owner_only(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        if self.bot.blacklist.pop(str(user.id), None) is None:
            await interaction.followup.send(f"⚠️ {user.mention} is not on the blacklist.", ephemeral=True)
            return
        await self._save()
        store.add_log("blacklist", action="remove", user_id=user.id, user=user.name, by=interaction.user.id)
        await interaction.followup.send(f"✅ {user.mention} has been removed from the blacklist.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Blacklist(bot))
