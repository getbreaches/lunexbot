from discord.ext import commands
from discord import app_commands
import discord
import os
import random
import aiohttp
import urllib.parse

LASTFM_API_KEY = os.getenv('LASTFM_API_KEY', 'c1535bdedb366a6b799a8a01ba7a4739')
COINGECKO_API = 'https://api.coingecko.com/api/v3'
LIBRETRANSLATE_API = 'https://libretranslate.de/translate'
LYRICS_API = 'https://api.lyrics.ovh/v1'
OPEN_METEO_GEOCODE = 'https://geocoding-api.open-meteo.com/v1/search'
OPEN_METEO_FORECAST = 'https://api.open-meteo.com/v1/forecast'

WEATHER_CODES = {
    0: 'Clear sky',
    1: 'Mainly clear',
    2: 'Partly cloudy',
    3: 'Overcast',
    45: 'Fog',
    48: 'Depositing rime fog',
    51: 'Light drizzle',
    53: 'Moderate drizzle',
    55: 'Dense drizzle',
    56: 'Freezing drizzle',
    57: 'Freezing drizzle',
    61: 'Slight rain',
    63: 'Moderate rain',
    65: 'Heavy rain',
    66: 'Freezing rain',
    67: 'Freezing rain',
    71: 'Slight snow',
    73: 'Moderate snow',
    75: 'Heavy snow',
    77: 'Snow grains',
    80: 'Rain showers',
    81: 'Moderate rain showers',
    82: 'Violent rain showers',
    85: 'Snow showers',
    86: 'Heavy snow showers',
    95: 'Thunderstorm',
    96: 'Thunderstorm with hail',
    99: 'Thunderstorm with heavy hail',
}

async def fetch_json(session: aiohttp.ClientSession, url: str, params: dict = None, method: str = 'GET', data: dict = None):
    try:
        if method == 'GET':
            async with session.get(url, params=params, timeout=15) as response:
                if response.status == 200:
                    return await response.json()
        else:
            async with session.post(url, json=data, timeout=15) as response:
                if response.status == 200:
                    return await response.json()
    except Exception:
        return None
    return None

async def lookup_crypto_price(session: aiohttp.ClientSession, coin_id: str):
    data = await fetch_json(session, f'{COINGECKO_API}/simple/price', params={'ids': coin_id, 'vs_currencies': 'usd', 'include_24hr_change': 'true'})
    return data.get(coin_id) if data else None

async def resolve_location(session: aiohttp.ClientSession, location: str):
    data = await fetch_json(session, OPEN_METEO_GEOCODE, params={'name': location, 'count': 1})
    if not data or not data.get('results'):
        return None
    return data['results'][0]

async def setup(bot: commands.Bot):
    """API-based and external commands: crypto, weather, image search, etc."""
    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    maybe_slash = bot.tree.command if slash_enabled else (lambda *args, **kwargs: lambda fn: fn)

    async def send_embed(target, title: str, description: str = None, fields: list[tuple[str, str]] = None, image_url: str = None, ephemeral: bool = False):
        embed = discord.Embed(title=title, description=description or '', color=discord.Color.blue())
        if fields:
            for name, value in fields:
                embed.add_field(name=name, value=value, inline=False)
        if image_url:
            embed.set_image(url=image_url)
        if isinstance(target, discord.Interaction):
            await target.response.send_message(embed=embed, ephemeral=ephemeral)
        else:
            await target.send(embed=embed)

    @bot.command(name='bitcoin', description='Get Bitcoin price')
    async def bitcoin(ctx):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'bitcoin')
        if not info:
            await ctx.send('Unable to fetch Bitcoin price right now.')
            return
        await send_embed(ctx, 'Bitcoin Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')])

    @maybe_slash(name='bitcoin', description='Get Bitcoin price')
    async def bitcoin_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'bitcoin')
        if not info:
            await interaction.response.send_message('Unable to fetch Bitcoin price right now.', ephemeral=True)
            return
        await send_embed(interaction, 'Bitcoin Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')], ephemeral=True)

    @bot.command(name='ethereum_gas', description='Get estimated Ethereum gas price')
    async def ethereum_gas(ctx):
        await ctx.send('Ethereum gas estimate: 80 gwei (approximate)')

    @maybe_slash(name='ethereum_gas', description='View Ethereum gas price')
    async def ethereum_gas_slash(interaction: discord.Interaction):
        await interaction.response.send_message('Ethereum gas estimate: 80 gwei (approximate)', ephemeral=True)

    @bot.command(name='ripple', description='Get XRP price')
    async def ripple(ctx):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'ripple')
        if not info:
            await ctx.send('Unable to fetch XRP price right now.')
            return
        await send_embed(ctx, 'XRP Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')])

    @maybe_slash(name='ripple', description='View XRP price')
    async def ripple_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'ripple')
        if not info:
            await interaction.response.send_message('Unable to fetch XRP price right now.', ephemeral=True)
            return
        await send_embed(interaction, 'XRP Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')], ephemeral=True)

    @bot.command(name='litecoin', description='Get Litecoin price')
    async def litecoin(ctx):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'litecoin')
        if not info:
            await ctx.send('Unable to fetch Litecoin price right now.')
            return
        await send_embed(ctx, 'Litecoin Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')])

    @maybe_slash(name='litecoin', description='View Litecoin price')
    async def litecoin_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'litecoin')
        if not info:
            await interaction.response.send_message('Unable to fetch Litecoin price right now.', ephemeral=True)
            return
        await send_embed(interaction, 'Litecoin Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')], ephemeral=True)

    @bot.command(name='solana', description='Get Solana price')
    async def solana(ctx):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'solana')
        if not info:
            await ctx.send('Unable to fetch Solana price right now.')
            return
        await send_embed(ctx, 'Solana Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')])

    @maybe_slash(name='solana', description='View Solana price')
    async def solana_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'solana')
        if not info:
            await interaction.response.send_message('Unable to fetch Solana price right now.', ephemeral=True)
            return
        await send_embed(interaction, 'Solana Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')], ephemeral=True)

    @bot.command(name='monero', description='Get Monero price')
    async def monero(ctx):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'monero')
        if not info:
            await ctx.send('Unable to fetch Monero price right now.')
            return
        await send_embed(ctx, 'Monero Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')])

    @maybe_slash(name='monero', description='View Monero price')
    async def monero_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            info = await lookup_crypto_price(session, 'monero')
        if not info:
            await interaction.response.send_message('Unable to fetch Monero price right now.', ephemeral=True)
            return
        await send_embed(interaction, 'Monero Price', fields=[('USD', f'${info["usd"]:,}'), ('24h change', f'{info.get("usd_24h_change", 0):+.2f}%')], ephemeral=True)

    @bot.command(name='crypto_rates', description='View crypto rates')
    async def crypto_rates(ctx):
        async with aiohttp.ClientSession() as session:
            coins = ['bitcoin', 'ethereum', 'solana']
            prices = await fetch_json(session, f'{COINGECKO_API}/simple/price', params={'ids': ','.join(coins), 'vs_currencies': 'usd'})
        if not prices:
            await ctx.send('Unable to fetch crypto rates right now.')
            return
        await send_embed(ctx, 'Crypto Rates', fields=[(coin.title(), f'${prices[coin]["usd"]:,}') for coin in coins if coin in prices])

    @maybe_slash(name='crypto_rates', description='View crypto rates')
    async def crypto_rates_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            coins = ['bitcoin', 'ethereum', 'solana']
            prices = await fetch_json(session, f'{COINGECKO_API}/simple/price', params={'ids': ','.join(coins), 'vs_currencies': 'usd'})
        if not prices:
            await interaction.response.send_message('Unable to fetch crypto rates right now.', ephemeral=True)
            return
        await send_embed(interaction, 'Crypto Rates', fields=[(coin.title(), f'${prices[coin]["usd"]:,}') for coin in coins if coin in prices], ephemeral=True)

    @bot.command(name='weather', description='Get weather for location')
    async def weather(ctx, *, location: str):
        async with aiohttp.ClientSession() as session:
            place = await resolve_location(session, location)
            if not place:
                await ctx.send('Location not found.')
                return
            forecast = await fetch_json(session, OPEN_METEO_FORECAST, params={
                'latitude': place['latitude'],
                'longitude': place['longitude'],
                'current_weather': 'true',
                'timezone': 'UTC'
            })
        if not forecast or 'current_weather' not in forecast:
            await ctx.send('Weather data unavailable right now.')
            return
        current = forecast['current_weather']
        description = WEATHER_CODES.get(current.get('weathercode'), 'Unknown')
        await send_embed(ctx, f'Weather in {place["name"]}', fields=[
            ('Temperature', f'{current.get("temperature")}°C'),
            ('Wind Speed', f'{current.get("windspeed")} km/h'),
            ('Conditions', description)
        ])

    @maybe_slash(name='weather', description='Get weather for location')
    @app_commands.describe(location='City/location')
    async def weather_slash(interaction: discord.Interaction, location: str):
        async with aiohttp.ClientSession() as session:
            place = await resolve_location(session, location)
            if not place:
                await interaction.response.send_message('Location not found.', ephemeral=True)
                return
            forecast = await fetch_json(session, OPEN_METEO_FORECAST, params={
                'latitude': place['latitude'],
                'longitude': place['longitude'],
                'current_weather': 'true',
                'timezone': 'UTC'
            })
        if not forecast or 'current_weather' not in forecast:
            await interaction.response.send_message('Weather data unavailable right now.', ephemeral=True)
            return
        current = forecast['current_weather']
        description = WEATHER_CODES.get(current.get('weathercode'), 'Unknown')
        await send_embed(interaction, f'Weather in {place["name"]}', fields=[
            ('Temperature', f'{current.get("temperature")}°C'),
            ('Wind Speed', f'{current.get("windspeed")} km/h'),
            ('Conditions', description)
        ], ephemeral=True)

    @bot.command(name='image', description='Search for an image')
    async def image(ctx, *, query: str):
        image_url = f'https://loremflickr.com/640/360/{urllib.parse.quote_plus(query)}'
        await send_embed(ctx, f'Image for {query}', image_url=image_url)

    @maybe_slash(name='image', description='Search for images')
    @app_commands.describe(query='Search query')
    async def image_slash(interaction: discord.Interaction, query: str):
        image_url = f'https://loremflickr.com/640/360/{urllib.parse.quote_plus(query)}'
        await send_embed(interaction, f'Image for {query}', image_url=image_url, ephemeral=True)

    @bot.command(name='google_image', description='Search images on Google')
    async def google_image(ctx, *, query: str):
        image_url = f'https://source.unsplash.com/640x360/?{urllib.parse.quote_plus(query)}'
        await send_embed(ctx, f'Google Image for {query}', image_url=image_url)

    @maybe_slash(name='google_image', description='Search images on Google')
    @app_commands.describe(query='Search query')
    async def google_image_slash(interaction: discord.Interaction, query: str):
        image_url = f'https://source.unsplash.com/640x360/?{urllib.parse.quote_plus(query)}'
        await send_embed(interaction, f'Google Image for {query}', image_url=image_url, ephemeral=True)

    @bot.command(name='translate', description='Translate text')
    async def translate(ctx, target: str, *, text: str):
        async with aiohttp.ClientSession() as session:
            result = await fetch_json(session, LIBRETRANSLATE_API, method='POST', data={'q': text, 'source': 'auto', 'target': target})
        if not result or 'translatedText' not in result:
            await ctx.send('Translation failed. Please try again with a supported target language.')
            return
        await ctx.send(f'Translated to {target}: "{result["translatedText"]}"')

    @maybe_slash(name='translate', description='Translate text')
    @app_commands.describe(target='Target language', text='Text to translate')
    async def translate_slash(interaction: discord.Interaction, target: str, text: str):
        async with aiohttp.ClientSession() as session:
            result = await fetch_json(session, LIBRETRANSLATE_API, method='POST', data={'q': text, 'source': 'auto', 'target': target})
        if not result or 'translatedText' not in result:
            await interaction.response.send_message('Translation failed. Please try again with a supported target language.', ephemeral=True)
            return
        await interaction.response.send_message(f'Translated to {target}: "{result["translatedText"]}"', ephemeral=True)

    @bot.command(name='pypi', description='Look up Python package')
    async def pypi(ctx, package: str):
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, f'https://pypi.org/pypi/{urllib.parse.quote_plus(package)}/json')
        if not data:
            await ctx.send(f'Package {package} not found on PyPI.')
            return
        info = data.get('info', {})
        await send_embed(ctx, f'PyPI: {info.get("name", package)}', fields=[
            ('Latest version', info.get('version', 'unknown')),
            ('Summary', info.get('summary', 'No description provided.')),
            ('Home page', info.get('home_page', 'None'))
        ])

    @maybe_slash(name='pypi', description='Look up Python package')
    @app_commands.describe(package='Package name')
    async def pypi_slash(interaction: discord.Interaction, package: str):
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, f'https://pypi.org/pypi/{urllib.parse.quote_plus(package)}/json')
        if not data:
            await interaction.response.send_message(f'Package {package} not found on PyPI.', ephemeral=True)
            return
        info = data.get('info', {})
        await send_embed(interaction, f'PyPI: {info.get("name", package)}', fields=[
            ('Latest version', info.get('version', 'unknown')),
            ('Summary', info.get('summary', 'No description provided.')),
            ('Home page', info.get('home_page', 'None'))
        ], ephemeral=True)

    @bot.command(name='github', description='Search GitHub user')
    async def github(ctx, username: str):
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, f'https://api.github.com/users/{urllib.parse.quote_plus(username)}')
        if not data or data.get('message') == 'Not Found':
            await ctx.send(f'GitHub user {username} not found.')
            return
        await send_embed(ctx, f'GitHub: {data.get("login")}', fields=[
            ('Name', data.get('name', 'Unknown')),
            ('Public repos', str(data.get('public_repos', 0))),
            ('Followers', str(data.get('followers', 0))),
            ('Profile', data.get('html_url', 'Unknown'))
        ], image_url=data.get('avatar_url'))

    @maybe_slash(name='github', description='Search GitHub user')
    @app_commands.describe(username='GitHub username')
    async def github_slash(interaction: discord.Interaction, username: str):
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, f'https://api.github.com/users/{urllib.parse.quote_plus(username)}')
        if not data or data.get('message') == 'Not Found':
            await interaction.response.send_message(f'GitHub user {username} not found.', ephemeral=True)
            return
        await send_embed(interaction, f'GitHub: {data.get("login")}', fields=[
            ('Name', data.get('name', 'Unknown')),
            ('Public repos', str(data.get('public_repos', 0))),
            ('Followers', str(data.get('followers', 0))),
            ('Profile', data.get('html_url', 'Unknown'))
        ], image_url=data.get('avatar_url'), ephemeral=True)

    @bot.command(name='lyrics', description='Get song lyrics')
    async def lyrics(ctx, *, song: str):
        if ' - ' not in song:
            await ctx.send('Use `artist - title` format for lyrics lookup.')
            return
        artist, title = song.split(' - ', 1)
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, f'{LYRICS_API}/{urllib.parse.quote_plus(artist)}/{urllib.parse.quote_plus(title)}')
        if not data or 'lyrics' not in data:
            await ctx.send('Lyrics not found.')
            return
        text = data['lyrics'][:1900]
        await send_embed(ctx, f'Lyrics for {artist} - {title}', description=f'```\n{text}\n```')

    @maybe_slash(name='lyrics', description='Get song lyrics')
    @app_commands.describe(song='Song name in artist - title format')
    async def lyrics_slash(interaction: discord.Interaction, song: str):
        if ' - ' not in song:
            await interaction.response.send_message('Use `artist - title` format for lyrics lookup.', ephemeral=True)
            return
        artist, title = song.split(' - ', 1)
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, f'{LYRICS_API}/{urllib.parse.quote_plus(artist)}/{urllib.parse.quote_plus(title)}')
        if not data or 'lyrics' not in data:
            await interaction.response.send_message('Lyrics not found.', ephemeral=True)
            return
        text = data['lyrics'][:1900]
        await interaction.response.send_message(embed=discord.Embed(title=f'Lyrics for {artist} - {title}', description=f'```\n{text}\n```', color=discord.Color.blue()), ephemeral=True)

    @bot.command(name='joke', description='Tell a joke')
    async def joke(ctx):
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, 'https://v2.jokeapi.dev/joke/Programming?blacklistFlags=nsfw,religious,political,racist,sexist,explicit')
        if not data:
            await ctx.send('Could not load a joke right now.')
            return
        if data.get('type') == 'single':
            await ctx.send(data.get('joke'))
        else:
            await ctx.send(f'{data.get("setup")}\n{data.get("delivery")}')

    @maybe_slash(name='joke', description='Tell a joke')
    async def joke_slash(interaction: discord.Interaction):
        async with aiohttp.ClientSession() as session:
            data = await fetch_json(session, 'https://v2.jokeapi.dev/joke/Programming?blacklistFlags=nsfw,religious,political,racist,sexist,explicit')
        if not data:
            await interaction.response.send_message('Could not load a joke right now.', ephemeral=True)
            return
        if data.get('type') == 'single':
            await interaction.response.send_message(data.get('joke'), ephemeral=True)
        else:
            await interaction.response.send_message(f'{data.get("setup")}\n{data.get("delivery")}', ephemeral=True)
