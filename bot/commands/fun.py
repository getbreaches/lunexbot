from discord.ext import commands
from discord import app_commands
import discord
import aiohttp
import io
import os
import random
import re


def _uwuify(text: str) -> str:
    replacements = {
        'r': 'w',
        'l': 'w',
        'R': 'W',
        'L': 'W',
        ' no ': ' nyo ',
        ' No ': ' Nyo ',
        'ove': 'uv',
        'th': 'd',
    }
    result = text
    for old, new in replacements.items():
        result = result.replace(old, new)
    return f'uwu {result} >w<'


async def _send_as_webhook(channel: discord.abc.Messageable, user: discord.User, content: str):
    avatar_url = None
    try:
        avatar_url = str(user.display_avatar.replace(format='png', size=128).url)
    except Exception:
        avatar_url = None

    webhook = None
    try:
        webhook = await channel.create_webhook(name=user.display_name[:80])
        await webhook.send(content, username=user.display_name, avatar_url=avatar_url, wait=True)
    finally:
        if webhook is not None:
            try:
                await webhook.delete()
            except Exception:
                pass


async def setup(bot: commands.Bot):
    """Fun and image commands: wiggle, happy, peck, etc."""
    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    maybe_slash = bot.tree.command if slash_enabled else (lambda *args, **kwargs: lambda fn: fn)

    def _build_fun_embed(message: str) -> discord.Embed:
        return discord.Embed(description=message, color=discord.Color.blurple())

    async def send_gif_url(target, message: str, gif_url: str):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(gif_url) as resp:
                    if resp.status != 200:
                        raise RuntimeError('Failed to fetch GIF')
                    data = await resp.read()
            image_file = discord.File(io.BytesIO(data), filename='fun.gif')
            embed = _build_fun_embed(message)
            if hasattr(target, 'response') and isinstance(target, discord.Interaction):
                await target.response.send_message(embed=embed)
                await target.followup.send(file=image_file)
            else:
                await target.send(embed=embed)
                await target.send(file=image_file)
        except Exception:
            if hasattr(target, 'response') and isinstance(target, discord.Interaction):
                await target.response.send_message(f'{message}\n{gif_url}')
            else:
                await target.send(f'{message}\n{gif_url}')
    
    # Simple text-based fun commands with random responses
    fun_commands = {
        'wiggle': ['*wiggles*', 'The user wiggles around', 'wiggles excitedly'],
        'happy': ['*is happy*', 'looks very happy', 'has a huge smile'],
        'peck': ['*pecks cheek*', 'gives a peck', '*smooch*'],
        'hearts': ['💗💗💗', 'shows lots of love', '❤️❤️❤️'],
        'wink': ['*winks*', 'gives a wink 😉', 'winky face'],
        'yawn': ['*yawn*', 'is tired', '*big yawn*'],
        'lurk': ['is lurking now', '*hides in shadows*', 'lurks in the dark'],
        'neon': ['neon aesthetic', 'neon vibes', '✨neon✨'],
        'warp': ['*warps away*', 'teleports away', 'vanishes in a puff'],
        'sleep': ['*sleeping*', 'is taking a nap zzz', 'sleeps peacefully'],
        'poke': ['*poke poke*', 'prods with finger', 'gets poked'],
        'cuddle': ['*cuddles*', 'gets a warm cuddle', 'snuggles close'],
        'hug': ['*hugs*', 'gets a big hug', 'warm embrace'],
        'kiss': ['*kisses*', 'gets kissed', '*smooch*'],
        'slap': ['*slaps*', 'gets slapped', 'gets a smack'],
        'wave': ['*waves*', 'waves hello', 'waves goodbye'],
        'laugh': ['*laughs*', 'laughs out loud', 'hahahaha'],
        'cry': ['*cries*', 'cries sadly', '*sob*'],
        'angry': ['*angry*', 'is very mad', 'rage!'],
        'blush': ['*blushes*', 'turns red', 'looks embarrassed'],
        'smile': ['*smiles*', 'grins widely', 'happy smile'],
        'thumbsup': ['👍', '*thumbs up*', 'approves'],
        'nope': ['nope', 'absolutely not', 'no way'],
        'handshake': ['*handshake*', 'shakes hands', 'greeting'],
        'punch': ['*punches*', 'throws a punch', 'pow!'],
        'kick': ['*kicks*', 'delivers a kick', 'high kick'],
        'shoot': ['*pew pew*', 'shoots', '*bang bang*'],
        'bomb': ['*explosion*', 'BOOM!', '*kaboom*'],
        'run': ['*runs*', 'sprints away', 'flees'],
        'spin': ['*spins*', 'whirl!', 'spinning around'],
        'dance': ['*dances*', 'grooves', 'busts a move'],
        'eat': ['*nom nom*', 'eats', 'munch munch'],
        'drink': ['*sips*', 'takes a drink', 'cheers!'],
        'smoke': ['*smoking*', 'exhales', 'puff puff'],
        'iq': ['has big brain energy', 'big brain', 'genius level'],
        'roast': ['*roasted*', 'gets burnt', 'ouch!'],
        'bite': ['*bites*', 'nom', 'chomp'],
        'spank': ['*smack*', 'gets spanked', 'ouch!'],
        'pat': ['*pats head*', 'nice pat', 'there there'],
        'pout': ['*pouty face*', 'pouts', 'sad face'],
        'shrug': ['¯\\_(ツ)_/¯', 'shrugs', 'dunno'],
        'facepalm': ['*facepalm*', 'smacks forehead', 'oh no'],
        'yeet': ['*yeets*', 'YEET', 'launches'],
    }

    command_gifs = {
        'wiggle': [
            'https://media.tenor.com/jtOpsKvzJUgAAAAC/hojo-shise.gif',
            'https://media.tenor.com/Aki3YZ3r1swAAAAC/jiggle-bells-anime.gif',
            'https://media.tenor.com/eFlrIieCmvUAAAAC/kita-bocchi-the-rock.gif',
        ],
        'yawn': [
            'https://media.tenor.com/zkYpXuUgFGAAAAAC/anime-yawn.gif',
            'https://media.tenor.com/1UjVG4tHsPQAAAAd/lucky-star-yawn.gif',
            'https://media.tenor.com/TTC9LXkJakUAAAAC/cute-sleepy.gif',
        ],
        'poke': [
            'https://media.tenor.com/iu_Lnd86GxAAAAAC/nekone-utawarerumono.gif',
            'https://media.tenor.com/ryHZtplIvtoAAAAC/poke-eyes.gif',
            'https://media.tenor.com/fSmSy3vPFY4AAAAC/jxvierre-anime.gif',
        ],
        'blush': [
            'https://media.tenor.com/CrKRzyOTpesAAAAC/anime-anime-blush.gif',
            'https://media.tenor.com/DLir-ShS_BsAAAAC/marin-marin-kitagawa.gif',
            'https://media.tenor.com/49Anku3CpgYAAAAC/marin-kitagawa.gif',
        ],
        'angry': [
            'https://media.tenor.com/pbqNBWOx6xUAAAAC/annoyed-anime-girl-annoyed.gif',
            'https://media.tenor.com/cYRAeQqpaUMAAAAC/anime-angry-slow-loop.gif',
            'https://media.tenor.com/MvKZZ7JCkUMAAAAC/anime-angry.gif',
        ],
    }
    
    for cmd_name, responses in fun_commands.items():
        if bot.get_command(cmd_name):
            continue

        async def fun_cmd_prefix(ctx, user: discord.User = None, _name: str = cmd_name, _responses=responses):
            if user:
                message = f'{ctx.author.mention} {random.choice(_responses)} {user.mention}'
            else:
                message = f'{ctx.author.mention} {random.choice(_responses)}'
            gif_url = random.choice(command_gifs.get(_name, [])) if _name in command_gifs else None
            if gif_url:
                await send_gif_url(ctx, message, gif_url)
            else:
                await ctx.send(message)

        fun_cmd_prefix.__name__ = f'{cmd_name}_prefix'
        bot.add_command(commands.Command(fun_cmd_prefix, name=cmd_name, description=f'{cmd_name} action'))

        if bot.tree.get_command(cmd_name):
            continue

        def make_slash(command_name, responses):
            @maybe_slash(name=command_name, description=f'{command_name} action')
            @app_commands.describe(user='Target user (optional)')
            async def fun_cmd_slash(interaction: discord.Interaction, user: discord.User = None):
                if user:
                    content = f'{interaction.user.mention} {random.choice(responses)} {user.mention}'
                else:
                    content = f'{interaction.user.mention} {random.choice(responses)}'
                gif_url = random.choice(command_gifs.get(command_name, [])) if command_name in command_gifs else None
                if gif_url:
                    await send_gif_url(interaction, content, gif_url)
                else:
                    await interaction.response.send_message(content)
            fun_cmd_slash.__name__ = f'{command_name}_slash'
            return fun_cmd_slash

        make_slash(cmd_name, responses)
    
    @bot.command(name='didyoumean', description='Did you mean meme')
    async def didyoumean_prefix(ctx, top: str, bottom: str):
        await ctx.send(f'Did you mean {bottom}? No, {top}.')

    @bot.tree.command(name='didyoumean', description='Did you mean meme')
    @app_commands.describe(top='Top text', bottom='Bottom text')
    async def didyoumean_slash(interaction: discord.Interaction, top: str, bottom: str):
        await interaction.response.send_message(f'Did you mean {bottom}? No, {top}.')
    
    @bot.command(name='pooh', description='Winnie the Pooh meme')
    async def pooh_prefix(ctx, text1: str, text2: str):
        await ctx.send(f'Pooh rejects: {text1}\nPooh accepts: {text2}')

    @bot.tree.command(name='pooh', description='Winnie the Pooh meme')
    @app_commands.describe(text1='First text', text2='Second text')
    async def pooh_slash(interaction: discord.Interaction, text1: str, text2: str):
        await interaction.response.send_message(f'Pooh rejects: {text1}\nPooh accepts: {text2}')
    
    @bot.command(name='supreme', description='Supreme meme')
    async def supreme_prefix(ctx, text: str):
        await ctx.send(f'**SUPREME** {text}')

    @bot.tree.command(name='supreme', description='Supreme meme')
    @app_commands.describe(text='Text')
    async def supreme_slash(interaction: discord.Interaction, text: str):
        await interaction.response.send_message(f'**SUPREME** {text}')
    
    @bot.command(name='facts', description='Facts meme')
    async def facts_prefix(ctx, text: str):
        await ctx.send(f'📌 **FACTS**: {text}')

    @bot.tree.command(name='facts', description='Facts meme')
    @app_commands.describe(text='Text')
    async def facts_slash(interaction: discord.Interaction, text: str):
        await interaction.response.send_message(f'📌 **FACTS**: {text}')

    @bot.command(name='uwuify', description='Make text uwu')
    async def uwuify_prefix(ctx, *, content: str = None):
        if not content:
            return await ctx.send('Usage: ,uwuify [@user] [text]')

        target_user = ctx.author
        raw_text = content.strip()
        if ctx.message.mentions:
            target_user = ctx.message.mentions[0]
            raw_text = re.sub(r'^<@!?(\d+)>\s*', '', raw_text, count=1).strip()

        if ctx.guild and ctx.message.mentions and not raw_text:
            watched = ctx.bot.uwuify_targets.setdefault(ctx.guild.id, set())
            watched.add(target_user.id)
            await ctx.send(f'Now uwuifying {target_user.mention} on every new message until unuwuified.')
            return

        if not raw_text:
            raw_text = 'hewwo, i just wanted to say hi! uwu'

        result = _uwuify(raw_text)
        try:
            await _send_as_webhook(ctx.channel, target_user, result)
            try:
                await ctx.message.delete()
            except Exception:
                pass
        except Exception:
            await ctx.send(result)

    @bot.command(name='unuwuify', description='Stop uwuifying a user')
    async def unuwuify_prefix(ctx, *, content: str = None):
        target_user = ctx.author
        if content and ctx.message.mentions:
            target_user = ctx.message.mentions[0]
            if target_user.id != ctx.author.id and not ctx.author.guild_permissions.manage_guild:
                return await ctx.send('You do not have permission to unuwuify someone else.')

        if not ctx.guild:
            return await ctx.send('This command only works in servers.')

        watched = ctx.bot.uwuify_targets.setdefault(ctx.guild.id, set())
        if target_user.id in watched:
            watched.remove(target_user.id)
            await ctx.send(f'{target_user.mention} is no longer being uwuified.')
        else:
            await ctx.send(f'{target_user.mention} was not being uwuified.')

    @bot.tree.command(name='uwuify', description='Make text uwu')
    @app_commands.describe(user='Target user (optional)', text='Text to uwuify')
    async def uwuify_slash(interaction: discord.Interaction, user: discord.User = None, text: str = None):
        target_user = user or interaction.user
        if interaction.guild and user and not text:
            watched = interaction.client.uwuify_targets.setdefault(interaction.guild.id, set())
            watched.add(target_user.id)
            return await interaction.response.send_message(f'Now uwuifying {target_user.mention} on every new message until unuwuified.', ephemeral=True)

        raw_text = text or 'hewwo, i just wanted to say hi! uwu'
        result = _uwuify(raw_text)
        try:
            if interaction.channel is None:
                raise RuntimeError('No channel to send webhook in')
            await _send_as_webhook(interaction.channel, target_user, result)
            await interaction.response.send_message('UwU message sent!', ephemeral=True)
        except Exception:
            await interaction.response.send_message(result)

    @bot.tree.command(name='unuwuify', description='Stop uwuifying a user')
    @app_commands.describe(user='Target user (optional)')
    async def unuwuify_slash(interaction: discord.Interaction, user: discord.User = None):
        target_user = user or interaction.user
        if target_user.id != interaction.user.id and not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message('You do not have permission to unuwuify someone else.', ephemeral=True)
        if not interaction.guild:
            return await interaction.response.send_message('This command only works in servers.', ephemeral=True)

        watched = interaction.client.uwuify_targets.setdefault(interaction.guild.id, set())
        if target_user.id in watched:
            watched.remove(target_user.id)
            await interaction.response.send_message(f'{target_user.mention} is no longer being uwuified.', ephemeral=True)
        else:
            await interaction.response.send_message(f'{target_user.mention} was not being uwuified.', ephemeral=True)
    
    @bot.command(name='8ball', description='Ask magic 8ball')
    async def eightball_prefix(ctx, question: str):
        responses = [
            'Yes', 'No', 'Maybe', 'Ask again later', 'Definitely',
            'Absolutely not', 'For sure', 'Nope', 'Yep', 'Unclear'
        ]
        await ctx.send(f'🎱 {random.choice(responses)}')

    @bot.tree.command(name='8ball', description='Ask magic 8ball')
    @app_commands.describe(question='Question to ask')
    async def eightball_slash(interaction: discord.Interaction, question: str):
        responses = [
            'Yes', 'No', 'Maybe', 'Ask again later', 'Definitely',
            'Absolutely not', 'For sure', 'Nope', 'Yep', 'Unclear'
        ]
        await interaction.response.send_message(f'🎱 {random.choice(responses)}')
    
    @bot.command(name='choose', description='Choose between options')
    async def choose_prefix(ctx, *, options: str):
        choices = [o.strip() for o in options.split('|')]
        await ctx.send(f'I choose: **{random.choice(choices)}**')

    @bot.tree.command(name='choose', description='Choose between options')
    @app_commands.describe(options='Options separated by |')
    async def choose_slash(interaction: discord.Interaction, options: str):
        choices = [o.strip() for o in options.split('|')]
        await interaction.response.send_message(f'I choose: **{random.choice(choices)}**')
    
    @bot.command(name='flip', description='Flip a coin')
    async def flip_prefix(ctx):
        await ctx.send(f'🪙 {random.choice(["Heads", "Tails"])}')

    @bot.tree.command(name='flip', description='Flip a coin')
    async def flip_slash(interaction: discord.Interaction):
        await interaction.response.send_message(f'🪙 {random.choice(["Heads", "Tails"])}')
    
    @bot.command(name='roll', description='Roll a die')
    async def roll_prefix(ctx, sides: int = 6):
        await ctx.send(f'🎲 You rolled: {random.randint(1, sides)}')

    @bot.tree.command(name='roll', description='Roll a die')
    @app_commands.describe(sides='Number of sides (default 6)')
    async def roll_slash(interaction: discord.Interaction, sides: int = 6):
        await interaction.response.send_message(f'🎲 You rolled: {random.randint(1, sides)}')
    
    @bot.command(name='rps', description='Rock paper scissors')
    async def rps_prefix(ctx, choice: str):
        bot_choice = random.choice(['rock', 'paper', 'scissors'])
        if choice.lower() == bot_choice:
            await ctx.send(f'You: {choice}, Me: {bot_choice} - **Tie!**')
        elif (choice.lower() == 'rock' and bot_choice == 'scissors') or \
             (choice.lower() == 'paper' and bot_choice == 'rock') or \
             (choice.lower() == 'scissors' and bot_choice == 'paper'):
            await ctx.send(f'You: {choice}, Me: {bot_choice} - **You won!**')
        else:
            await ctx.send(f'You: {choice}, Me: {bot_choice} - **I won!**')

    @bot.tree.command(name='rps', description='Rock paper scissors')
    @app_commands.describe(choice='rock, paper, or scissors')
    async def rps_slash(interaction: discord.Interaction, choice: str):
        bot_choice = random.choice(['rock', 'paper', 'scissors'])
        if choice.lower() == bot_choice:
            await interaction.response.send_message(f'You: {choice}, Me: {bot_choice} - **Tie!**')
        elif (choice.lower() == 'rock' and bot_choice == 'scissors') or \
             (choice.lower() == 'paper' and bot_choice == 'rock') or \
             (choice.lower() == 'scissors' and bot_choice == 'paper'):
            await interaction.response.send_message(f'You: {choice}, Me: {bot_choice} - **You won!**')
        else:
            await interaction.response.send_message(f'You: {choice}, Me: {bot_choice} - **I won!**')
