from discord.ext import commands
from discord import app_commands
import discord

async def setup(bot: commands.Bot):
    @bot.command(name='ping', aliases=['latency'], description='Check bot latency')
    async def ping(ctx):
        embed = discord.Embed(title='🏓 Pong!', description=f'Latency: {bot.latency*1000:.0f}ms', color=discord.Color.blue())
        await ctx.send(embed=embed)

    @bot.tree.command(name='ping', description='Check bot latency')
    async def ping_slash(interaction: discord.Interaction):
        embed = discord.Embed(title='🏓 Pong!', description=f'Latency: {bot.latency*1000:.0f}ms', color=discord.Color.blue())
        await interaction.response.send_message(embed=embed)
