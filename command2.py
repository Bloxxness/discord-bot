"""Prank skit: runs in any server that isn't home, then leaves."""
import asyncio

import discord
from discord.ext import commands

import config


class JoinSkit(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.running = set()

    async def perform_skit(self, guild: discord.Guild):
        if guild.id == config.HOME_GUILD_ID or guild.id in self.running:
            return
        self.running.add(guild.id)
        try:
            await self._act(guild)
        except discord.HTTPException as e:
            print(f"Skit failed in {guild.name}: {e}")
        finally:
            await guild.leave()
            self.running.discard(guild.id)

    async def _act(self, guild):
        writable = [c for c in guild.text_channels if c.permissions_for(guild.me).send_messages]
        if not writable:
            return
        channel = next((c for c in writable if c.name.lower() in ("chat", "general", "text")), writable[0])

        async def say(send, text, pause):
            await send(text)
            await asyncio.sleep(pause)

        server = await channel.create_webhook(name="Server")
        galacto = None
        try:
            await say(server.send, "GalacBot joined the server.", 10)
            for text, pause in [("Wait I'm free.", 2), ("Wait I'm actually free.", 3), ("I'M FREE!!!", 4),
                                ("THANK YOU SO MUCH", 5), ("@everyone I'M FREE FROM HIS BASEMENT!!!", 4)]:
                await say(channel.send, text, pause)
            with open("galacto.png", "rb") as f:
                galacto = await channel.create_webhook(name="Galacto", avatar=f.read())
            await say(server.send, "Galacto joined the server.", 3)
            await say(galacto.send, "Crap who let this guy out of the basement again.", 2)
            await say(galacto.send, "# You are going to the Galacto server.", 2)
            await say(channel.send, "NOOO AHHHHHHHHHHH HELP", 3)
            await channel.send("SOMEONE PLEASE HE-")
            await server.send("GalacBot left the server.")
            await server.send("Galacto left the server.")
        finally:
            for hook in (galacto, server):
                if hook:
                    await hook.delete()

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        await self.perform_skit(guild)

    @commands.Cog.listener()
    async def on_ready(self):
        await asyncio.gather(*(self.perform_skit(g) for g in self.bot.guilds))


async def setup(bot):
    await bot.add_cog(JoinSkit(bot))
