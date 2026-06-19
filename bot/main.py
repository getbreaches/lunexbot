import os
import sys
import asyncio
import logging
from pathlib import Path
from dotenv import load_dotenv
from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite

# Add parent directory to path for imports when run directly
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot import db
from bot.commands import loader

dotenv_path = Path(__file__).resolve().parents[1] / '.env'
if dotenv_path.exists():
    load_dotenv(dotenv_path)
else:
    logging.warning(f'.env file not found at {dotenv_path}. Make sure it exists and contains DISCORD_TOKEN.')

# Enable slash commands by default so every command can register as slash.
# If you want to disable slash registration, set ENABLE_SLASH_COMMANDS=0 in your .env.
os.environ.setdefault('ENABLE_SLASH_COMMANDS', '1')

TOKEN = os.getenv('DISCORD_TOKEN')
PREFIX = os.getenv('PREFIX', '!')
DATABASE = os.getenv('DATABASE', 'bot/data/database.sqlite3')

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('bot')

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True
intents.reactions = True
intents.messages = True
intents.voice_states = True

async def _get_prefix(bot, message):
    # Use per-guild prefix from DB when available, fall back to env PREFIX
    try:
        if message.guild is None:
            return PREFIX
        p = await db.get_guild_prefix(DATABASE, message.guild.id)
        return p or PREFIX
    except Exception:
        return PREFIX

# Use Bot with prefix commands (app_commands via decorator)
bot = commands.Bot(command_prefix=_get_prefix, intents=intents, help_command=None)
bot.started_at = None
bot.uwuify_targets = {}

# Global anti-spam cooldown: all users share a 2-second global limit per user
_global_cooldown = commands.Cooldown(1, 2.0)

async def _global_cooldown_check(ctx):
    """Global anti-spam check: 2 seconds between any commands per user"""
    retry_after = _global_cooldown.update_rate_limit()
    if retry_after:
        raise commands.CommandOnCooldown(_global_cooldown, retry_after, commands.BucketType.user)
    return True

bot.check(_global_cooldown_check)

@bot.event
async def on_ready():
    bot.started_at = discord.utils.utcnow()
    logger.info(f'Logged in as {bot.user} (id: {bot.user.id})')
    # Register command modules first so app_commands are available for sync
    await loader.register_commands(bot)
    logger.info('Commands registered')

    # Attempt to connect to Lavalink via wavelink if available
    try:
        import wavelink
        LAVALINK_HOST = os.getenv('LAVALINK_HOST', 'lavalink.jirayu.net')
        LAVALINK_PORT = int(os.getenv('LAVALINK_PORT', '13592'))
        LAVALINK_PASSWORD = os.getenv('LAVALINK_PASSWORD', 'youshallnotpass')
        LAVALINK_SECURE = os.getenv('LAVALINK_SECURE', '0') in ('1', 'true', 'True')
        protocol = 'https' if LAVALINK_SECURE else 'http'
        node_uri = f'{protocol}://{LAVALINK_HOST}:{LAVALINK_PORT}'

        if not wavelink.Pool.nodes:
            node = wavelink.Node(uri=node_uri, password=LAVALINK_PASSWORD, client=bot)
            await wavelink.Pool.connect(nodes=[node], client=bot)
            logger.info('Connected to Lavalink node %s:%s', LAVALINK_HOST, LAVALINK_PORT)
        else:
            logger.info('Wavelink node(s) already present')
    except Exception as e:
        logger.debug('Wavelink/Lavalink not configured or unavailable: %s', e)

    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name=f'{PREFIX}help | {len(bot.guilds)} servers'
        )
    )

    try:
        # If DEV_GUILD is set, or this bot is only in one guild, sync to that guild.
        dev_guild = os.getenv('DEV_GUILD')
        if dev_guild:
            guild_obj = discord.Object(id=int(dev_guild))
            synced = await bot.tree.sync(guild=guild_obj)
            logger.info(f'Synced {len(synced)} slash commands to dev guild {dev_guild}')
        
        # Always sync global commands
        global_synced = await bot.tree.sync()
        logger.info(f'Synced {len(global_synced)} global slash commands')
    except discord.app_commands.CommandLimitReached as e:
        logger.error('Failed to sync slash commands due to global limit. Set DEV_GUILD to a guild ID for guild-scoped slash command sync. Error: %s', e)
    except Exception as e:
        logger.error(f'Failed to sync slash commands: {e}')

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingRequiredArgument):
        return await ctx.reply(f'Missing argument: `{error.param.name}`')
    if isinstance(error, commands.MissingPermissions):
        return await ctx.reply('You do not have permission to use that command.')
    if isinstance(error, commands.BotMissingPermissions):
        return await ctx.reply('I do not have the required permissions to run that command.')
    if isinstance(error, commands.CommandOnCooldown):
        return await ctx.reply(f'This command is on cooldown. Try again in {error.retry_after:.1f}s.')
    logger.error('Command error', exc_info=error)
    await ctx.reply('An unexpected error occurred. Please try again later.')

@bot.event
async def on_app_command_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.CommandNotFound):
        return
    if isinstance(error, app_commands.MissingRequiredArgument):
        return await interaction.response.send_message(f'Missing argument: `{error.param.name}`', ephemeral=True)
    if isinstance(error, app_commands.MissingPermissions):
        return await interaction.response.send_message('You do not have permission to use that command.', ephemeral=True)
    if isinstance(error, app_commands.BotMissingPermissions):
        return await interaction.response.send_message('I do not have the required permissions to run that command.', ephemeral=True)
    if isinstance(error, app_commands.CommandOnCooldown):
        return await interaction.response.send_message(f'This command is on cooldown. Try again in {error.retry_after:.1f}s.', ephemeral=True)
    logger.error('App command error', exc_info=error)
    await interaction.response.send_message('An unexpected error occurred. Please try again later.', ephemeral=True)

@bot.event
async def on_message(message):
    if message.author.bot or message.webhook_id is not None:
        return

    if message.guild and message.content:
        watched = bot.uwuify_targets.get(message.guild.id, set())
        if message.author.id in watched:
            try:
                from bot.commands.fun import _uwuify, _send_as_webhook
                result = _uwuify(message.content)
                await _send_as_webhook(message.channel, message.author, result)
                await message.delete()
            except Exception:
                pass

        ctx = await bot.get_context(message)
        if ctx.command is not None:
            await bot.process_commands(message)
            return

        lower_content = message.content.lower()
        try:
            async with aiosqlite.connect(DATABASE) as conn:
                cur = await conn.execute('SELECT word FROM filters WHERE guild_id=?', (message.guild.id,))
                filters = [row[0] for row in await cur.fetchall()]
                for word in filters:
                    if word and word.lower() in lower_content:
                        # Don't delete or warn admins
                        try:
                            if getattr(message.author, 'guild_permissions', None) and message.author.guild_permissions.administrator:
                                return
                        except Exception:
                            pass
                        try:
                            await message.delete()
                        except Exception:
                            pass
                        await message.channel.send(
                            f'{message.author.mention} Please avoid filtered content.', delete_after=8
                        )
                        return

                cur = await conn.execute('SELECT trigger, response FROM autoresponder WHERE guild_id=?', (message.guild.id,))
                for trigger, response in await cur.fetchall():
                    if trigger and trigger.lower() in lower_content:
                        await message.channel.send(response)
                        break
        except Exception as e:
            logger.debug(f'Filter/auto-responder error: {e}')

    await bot.process_commands(message)

async def main():
    # ensure DB exists
    await db.init_db(DATABASE)
    await bot.start(TOKEN)

if __name__ == '__main__':
    asyncio.run(main())
