"""Fake "nuke" joke command (!nuke)."""
import asyncio

import discord
from discord.ext import commands

import config


class Nuke(commands.Cog):
    @commands.command(name="nuke")
    @commands.max_concurrency(1, commands.BucketType.channel)
    async def nuke(self, ctx):
        if ctx.author.id != config.OWNER_ID:
            await ctx.send("🚫 You lack the nuclear launch codes.")
            return
        embed = discord.Embed(title="⚠️ Server Nuke Initialized", color=discord.Color.red())
        embed.description = "Commencing in 30…"
        msg = await ctx.send(embed=embed)
        remaining = 30
        for step in (5, 5, 5, 5, 5, 1, 1, 1, 1, 1):  # fewer edits, no rate limits
            await asyncio.sleep(step)
            remaining -= step
            embed.description = f"Commencing in {remaining}…"
            await msg.edit(embed=embed)
        for _ in range(20):
            await ctx.send("# NUKED BY BLOXX")
        await ctx.send("jk lol 😭")


async def setup(bot):
    await bot.add_cog(Nuke())
