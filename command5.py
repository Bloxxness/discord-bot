"""Moderation: /warn /mute /unmute /kick /ban /warnings, plus AI-proposed actions."""
import asyncio
import json
import re
import time
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

import config
import storage
from memstore import store

MAX_TIMEOUT = timedelta(days=28)  # Discord's limit
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
ACTIONS = ("warn", "mute", "unmute", "kick", "ban")
PERMISSION = {"warn": "moderate_members", "mute": "moderate_members", "unmute": "moderate_members",
              "kick": "kick_members", "ban": "ban_members"}


def parse_duration(text):
    """'10m', '2h', '1d12h' -> timedelta, or None if invalid or over 28 days."""
    parts = re.findall(r"(\d+)\s*([smhdw])", text.lower())
    if not parts or re.sub(r"(\d+)\s*([smhdw])|\s", "", text.lower()):
        return None
    delta = timedelta(seconds=sum(int(n) * UNITS[u] for n, u in parts))
    return delta if timedelta(0) < delta <= MAX_TIMEOUT else None


class ConfirmView(discord.ui.View):
    def __init__(self, cog, guild, actor, action, target_id, reason, duration):
        super().__init__(timeout=60)
        self.cog, self.guild, self.actor = cog, guild, actor
        self.args = (action, target_id, reason, duration)
        self.message = None

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(content="⌛ Timed out, nothing was done.", view=None)
            except discord.HTTPException:
                pass

    async def interaction_check(self, interaction):
        if interaction.user.id == self.actor.id:
            return True
        await interaction.response.send_message("Only the person who asked can confirm this.", ephemeral=True)
        return False

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        self.stop()
        await interaction.response.defer()
        result = await self.cog.execute(self.guild, self.actor, *self.args)
        await interaction.edit_original_response(content=result, embed=None, view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(content="Cancelled.", embed=None, view=None)


class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.warns = storage.load("warns.json")
        self.lock = asyncio.Lock()

    # ---- core ----
    async def execute(self, guild, actor, action, target_id, reason, duration):
        """Do the action. Always returns a message for the person who asked."""
        reason = config.redact(reason).strip()[:400] or "No reason given"
        try:
            target_id = int(target_id)
        except (TypeError, ValueError):
            return "❌ That isn't a valid user ID."
        member = guild.get_member(target_id)
        error = self._refuse(guild, actor, member, target_id)
        if error:
            return error
        audit = f"{reason} (by {actor} / {actor.id})"
        try:
            if action == "warn":
                if member is None:
                    return "❌ That user isn't in this server."
                count = await self._add_warn(guild, member, actor, reason)
                await self._dm(member, f"You were warned in {guild.name}: {reason}")
                result = f"⚠️ Warned {member.mention} (warning #{count}): {reason}"
            elif action == "mute":
                delta = parse_duration(duration or "")
                if member is None:
                    return "❌ That user isn't in this server."
                if delta is None:
                    return "❌ Give a duration like 10m, 2h or 3d (28 days max)."
                await self._dm(member, f"You were muted in {guild.name} for {duration}: {reason}")
                await member.timeout(delta, reason=audit)
                result = f"🔇 Muted {member.mention} for {duration}: {reason}"
            elif action == "unmute":
                if member is None:
                    return "❌ That user isn't in this server."
                await member.timeout(None, reason=audit)
                result = f"🔊 Unmuted {member.mention}."
            elif action == "kick":
                if member is None:
                    return "❌ That user isn't in this server."
                await self._dm(member, f"You were kicked from {guild.name}: {reason}")
                await member.kick(reason=audit)
                result = f"👢 Kicked {member}: {reason}"
            elif action == "ban":
                user = member or await self.bot.fetch_user(target_id)
                await self._dm(member, f"You were banned from {guild.name}: {reason}")
                await guild.ban(user, reason=audit, delete_message_seconds=0)
                result = f"🔨 Banned {user}: {reason}"
            else:
                return "❌ Unknown action."
        except discord.Forbidden:
            return "❌ Discord says I don't have permission (check my role and its position)."
        except discord.NotFound:
            return "❌ I couldn't find that user."
        except discord.HTTPException as e:
            print(f"Moderation error: {e!r}")
            return "❌ Discord rejected that. Check the logs."
        store.add_log("moderation", action=action, user_id=target_id, by=actor.id, by_name=actor.name,
                      reason=reason, duration=duration or None, guild_id=guild.id)
        await self._log(guild, f"{result}\nBy: {actor.mention}")
        return result

    def _refuse(self, guild, actor, member, target_id):
        if target_id == actor.id:
            return "❌ You can't do that to yourself."
        if target_id == self.bot.user.id:
            return "❌ I won't do that to myself."
        if target_id in (config.OWNER_ID, guild.owner_id):
            return "❌ I can't act on the server or bot owner."
        if member is None:
            return None
        if member.bot and member.top_role >= guild.me.top_role:
            return "❌ That bot's role is above mine."
        if member.top_role >= guild.me.top_role:
            return "❌ That user's top role is at or above mine."
        if actor.id not in (config.OWNER_ID, guild.owner_id) and member.top_role >= actor.top_role:
            return "❌ That user's top role is at or above yours."
        return None

    async def _add_warn(self, guild, member, actor, reason):
        async with self.lock:
            entries = self.warns.setdefault(str(guild.id), {}).setdefault(str(member.id), [])
            entries.append({"reason": reason, "by": actor.id, "at": int(time.time())})
            text = json.dumps(self.warns, indent=4)
            await asyncio.to_thread(storage.save, "warns.json", text)
            return len(entries)

    async def _dm(self, member, text):
        if member is None:
            return
        try:
            await member.send(text)
        except discord.HTTPException:
            pass

    async def _log(self, guild, text):
        if not config.MOD_LOG_CHANNEL_ID:
            return
        channel = guild.get_channel(config.MOD_LOG_CHANNEL_ID)
        if channel:
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass

    # ---- AI-proposed actions ----
    async def propose(self, message, action, user_id, reason, duration):
        """Show a Confirm/Cancel card. Nothing happens until the owner clicks."""
        if action not in ACTIONS:
            return
        extra = f" for {duration}" if action == "mute" and duration else ""
        text = f"**Confirm:** {action}{extra} <@{user_id}> (`{user_id}`)\nReason: {config.redact(reason)[:400]}"
        view = ConfirmView(self, message.guild, message.author, action, user_id, reason, duration)
        view.message = await message.channel.send(text, view=view, allowed_mentions=discord.AllowedMentions.none())

    # ---- slash commands ----
    async def _slash(self, interaction, action, user, reason, duration=None):
        needed = PERMISSION[action]
        if interaction.user.id != config.OWNER_ID and not getattr(interaction.permissions, needed):
            await interaction.response.send_message("🚫 You don't have permission to do that.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        actor = interaction.guild.get_member(interaction.user.id) or interaction.user
        result = await self.execute(interaction.guild, actor, action, user.id, reason, duration)
        await interaction.followup.send(result, ephemeral=True)

    @app_commands.command(name="warn", description="Warn a member.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warn(self, interaction: discord.Interaction, user: discord.Member, reason: str):
        await self._slash(interaction, "warn", user, reason)

    @app_commands.command(name="mute", description="Time a member out (e.g. 10m, 2h, 3d; max 28d).")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def mute(self, interaction: discord.Interaction, user: discord.Member, duration: str, reason: str):
        await self._slash(interaction, "mute", user, reason, duration)

    @app_commands.command(name="unmute", description="Remove a member's timeout.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def unmute(self, interaction: discord.Interaction, user: discord.Member):
        await self._slash(interaction, "unmute", user, "Unmuted")

    @app_commands.command(name="kick", description="Kick a member.")
    @app_commands.default_permissions(kick_members=True)
    @app_commands.guild_only()
    async def kick(self, interaction: discord.Interaction, user: discord.Member, reason: str):
        await self._slash(interaction, "kick", user, reason)

    @app_commands.command(name="ban", description="Ban a user (they can be outside the server).")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.guild_only()
    async def ban(self, interaction: discord.Interaction, user: discord.User, reason: str):
        await self._slash(interaction, "ban", user, reason)

    @app_commands.command(name="warnings", description="List a member's warnings.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warnings(self, interaction: discord.Interaction, user: discord.User):
        if interaction.user.id != config.OWNER_ID and not interaction.permissions.moderate_members:
            await interaction.response.send_message("🚫 You don't have permission to do that.", ephemeral=True)
            return
        entries = self.warns.get(str(interaction.guild_id), {}).get(str(user.id), [])
        if not entries:
            await interaction.response.send_message(f"{user.mention} has no warnings.", ephemeral=True)
            return
        lines = [f"{i}. <t:{e['at']}:d> by <@{e['by']}>: {e['reason']}" for i, e in enumerate(entries[-15:], 1)]
        await interaction.response.send_message(f"**Warnings for {user.mention}**\n" + "\n".join(lines),
                                                ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Moderation(bot))
