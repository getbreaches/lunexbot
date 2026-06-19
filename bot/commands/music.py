"""Simple Lavalink-backed music commands with yt-dlp fallback.

This file provides `join` and `play` (prefix) commands and will fall back
to extracting a direct audio stream with `yt-dlp` and playing via
`discord.VoiceClient`+FFmpeg when Lavalink cannot play a track
(e.g. login/age/captcha restrictions).
"""
import asyncio
import os
import logging
from urllib.parse import urlparse, parse_qs

import discord
from discord.ext import commands
from discord import FFmpegPCMAudio

logger = logging.getLogger('bot.commands.music')

try:
    import wavelink
    WAVELINK_AVAILABLE = True
except Exception:
    wavelink = None
    WAVELINK_AVAILABLE = False

try:
    import yt_dlp as yt_dlp
    YTDL_AVAILABLE = True
except Exception:
    yt_dlp = None
    YTDL_AVAILABLE = False


def _is_url(text: str) -> bool:
    try:
        text = (text or '').strip()
        if not text:
            return False
        if ' ' in text:
            return False
        if '://' not in text:
            text = f'//{text}'
        parsed = urlparse(text)
        return bool(parsed.netloc and '.' in parsed.netloc)
    except Exception:
        return False


def _build_search_query(query: str) -> str:
    q = (query or '').strip()
    if not q:
        return ''
    lower = q.lower()
    if lower.startswith(('ytsearch:', 'scsearch:', 'spsearch:', 'http://', 'https://')) or _is_url(q):
        if _is_url(q) and not lower.startswith(('http://', 'https://')):
            return f'https://{q}'
        return q
    return f'ytsearch:{q}'


async def _extract_stream_url(url: str):
    """Use yt-dlp to get a playable stream URL synchronously in an executor."""
    if not YTDL_AVAILABLE or not url:
        return None, None

    def _sync_extract(u: str):
        try:
            ydl_opts = {'format': 'bestaudio', 'skip_download': True, 'quiet': True, 'no_warnings': True}
            # Optionally add 'cookiefile': 'cookies.txt' here if the user provides cookies
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(u, download=False)
                if isinstance(info, dict):
                    if info.get('url'):
                        return info.get('url'), info.get('title')
                    formats = info.get('formats') or []
                    for f in reversed(formats):
                        if f.get('acodec') and f.get('acodec') != 'none':
                            return f.get('url'), info.get('title')
        except Exception:
            return None, None
        return None, None

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _sync_extract, url)


async def setup(bot: commands.Bot):
    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    maybe_slash = bot.tree.command if slash_enabled else (lambda *a, **k: lambda f: f)

    if not WAVELINK_AVAILABLE:
        @bot.command(name='join')
        async def join_stub(ctx: commands.Context):
            await ctx.send('Music support unavailable: install `wavelink` and configure Lavalink. See MUSIC_SETUP.md')

        @bot.command(name='play')
        async def play_stub(ctx: commands.Context, *, query: str = None):
            await ctx.send('Music support unavailable: install `wavelink` and configure Lavalink. See MUSIC_SETUP.md')

        @maybe_slash(name='join', description='Join voice (requires music setup)')
        async def join_stub_slash(interaction: discord.Interaction):
            await interaction.response.send_message('Music support unavailable.', ephemeral=True)

        return

    # wavelink available: provide basic commands
    async def _safe_play(player, track_or_uri, ctx: commands.Context):
        """Try to play via Lavalink; if that fails attempt yt-dlp extraction and local playback."""
        try:
            # track_or_uri may be a wavelink.Track or a direct URL
            await player.play(track_or_uri)
            return True
        except Exception as exc:
            txt = str(exc).lower()
            logger.debug('Lavalink play failed: %s', exc)
            # Attempt fallback extraction + remote play; if remote fails, play locally
            candidate = None
            if hasattr(track_or_uri, 'uri'):
                candidate = track_or_uri.uri
            elif isinstance(track_or_uri, str):
                candidate = track_or_uri

            if candidate and YTDL_AVAILABLE:
                stream_url, title = await _extract_stream_url(candidate)
                if stream_url:
                    # try remote play of stream URL
                    try:
                        await player.play(stream_url)
                        if ctx:
                            await ctx.send(f'Played extracted stream: {title or candidate}')
                        return True
                    except Exception:
                        logger.debug('Remote play of extracted stream failed; trying local voice client')
                    # local voice client fallback
                    try:
                        voice_client = ctx.guild.voice_client
                        if not voice_client:
                            voice_client = await ctx.author.voice.channel.connect()
                        source = FFmpegPCMAudio(stream_url, before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5')
                        # stop existing playback if any
                        try:
                            if voice_client.is_playing():
                                voice_client.stop()
                        except Exception:
                            pass
                        voice_client.play(source)
                        if ctx:
                            await ctx.send(f'Playing extracted stream locally: {title or candidate}')
                        return True
                    except Exception as e:
                        logger.exception('Local playback failed: %s', e)
            return False

    async def _on_wavelink_track_end(*args, **kwargs):
        try:
            # wavelink may call this with different signatures; accept variable args
            player = args[0] if args else None
            gid = getattr(player, 'guild_id', None) or (getattr(player, 'guild', None) and player.guild.id)
            if gid is None:
                return
            q = QUEUES.get(gid)
            if not q:
                return
            if q.get('items'):
                next_item = q['items'].pop(0)
                if next_item.get('type') == 'wavelink':
                    try:
                        await player.play(next_item['track'])
                        q['now'] = next_item
                    except Exception:
                        logger.exception('Failed to play next wavelink track')
                elif next_item.get('type') == 'local':
                    # if a local item is queued after wavelink, try to get voice client and play locally
                    try:
                        guild = player.guild if getattr(player, 'guild', None) else None
                        if guild is None:
                            return
                        vc = guild.voice_client
                        if vc is None:
                            return
                        src = FFmpegPCMAudio(next_item['url'], before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5')
                        vc.play(src)
                        q['now'] = next_item
                    except Exception:
                        logger.exception('Failed to play queued local track after wavelink')
        except Exception:
            logger.exception('Error in wavelink track end handler')

    bot.add_listener(_on_wavelink_track_end, 'on_wavelink_track_end')

    # Simple per-guild queue storage for guilds
    QUEUES: dict[int, dict] = {}

    async def _play_next_for_guild(guild_id: int, channel: discord.abc.Messageable):
        try:
            q = QUEUES.setdefault(guild_id, {'items': [], 'now': None})
            if not q['items']:
                q['now'] = None
                return
            next_item = q['items'].pop(0)
            # local playback
            if next_item.get('type') == 'local':
                try:
                    guild = channel.guild if hasattr(channel, 'guild') else None
                    if guild is None:
                        return
                    vc = guild.voice_client
                    if vc is None:
                        return
                    src = FFmpegPCMAudio(next_item['url'], before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5')
                    vc.play(src, after=lambda e: asyncio.create_task(_play_next_for_guild(guild_id, channel)))
                    q['now'] = next_item
                    try:
                        await channel.send(f"Now playing: {next_item.get('title')}")
                    except Exception:
                        pass
                except Exception:
                    logger.exception('Failed to play queued local track')
            # wavelink playback
            elif next_item.get('type') == 'wavelink' and WAVELINK_AVAILABLE:
                try:
                    node = None
                    try:
                        node = wavelink.Pool.get_node()
                    except Exception:
                        node = None
                    if not node:
                        return
                    player = node.get_player(guild_id)
                    await player.play(next_item['track'])
                    q['now'] = next_item
                    try:
                        await channel.send(f"Now playing: {next_item.get('title')}")
                    except Exception:
                        pass
                except Exception:
                    logger.exception('Failed to play queued wavelink track')
        except Exception:
            logger.exception('Error in _play_next_for_guild')

    @bot.command(name='join')
    async def join(ctx: commands.Context):
        if ctx.author.voice is None:
            await ctx.send('You are not in a voice channel.')
            return
        try:
            vc = ctx.author.voice.channel
            # prefer existing voice client
            voice_client = ctx.guild.voice_client
            if voice_client and getattr(voice_client, 'is_connected', lambda: False)():
                await ctx.send(f'Already connected to {voice_client.channel.name}')
                return

            # Prefer connecting via wavelink Player if available (requires Lavalink)
            if WAVELINK_AVAILABLE:
                try:
                    node = None
                    try:
                        node = wavelink.Pool.get_node()
                    except Exception:
                        node = None
                    if node:
                        # connect as a wavelink player which uses Lavalink
                        player = await vc.connect(cls=wavelink.Player, self_mute=False, self_deaf=True)
                        await ctx.send(f'Joined {vc.name} via Lavalink')
                        return
                except Exception:
                    # fallthrough to local connect attempt
                    logger.debug('Wavelink connect failed, will try local backend')

            # Local discord voice requires optional `davey` backend; check before connecting
            try:
                import davey  # type: ignore
                davey_available = True
            except Exception:
                davey_available = False

            if not davey_available:
                await ctx.send('Voice is not available locally: install `davey` for local voice or configure Lavalink/wavelink to use music commands.')
                return

            voice_client = await vc.connect()
            await ctx.send(f'Joined {vc.name} (local)')
        except Exception as e:
            logger.exception('Join failed: %s', e)
            await ctx.send('Failed to join voice channel.')

    @bot.command(name='play')
    async def play(ctx: commands.Context, *, query: str):
        if ctx.author.voice is None:
            await ctx.send('You are not in a voice channel.')
            return
        if not query:
            await ctx.send('Provide a search term or URL.')
            return

        node = None
        try:
            node = wavelink.Pool.get_node()
        except Exception:
            node = None

        # Try to use wavelink if available and node present, otherwise fallback to local playback
        search_query = _build_search_query(query)
        if not search_query:
            await ctx.send('Empty query.')
            return

        voice_client = ctx.guild.voice_client
        # If no voice client, prefer wavelink; if falling back to local, ensure `davey` is installed
        if not voice_client or not getattr(voice_client, 'is_connected', lambda: False)():
            # If we can use wavelink/Lavalink, it will manage voice; otherwise require davey for local connect
            if WAVELINK_AVAILABLE:
                # let the later wavelink branch create or use its player; for local playback we still need a discord voice client
                try:
                    node = wavelink.Pool.get_node()
                except Exception:
                    node = None
                if not node:
                    # no Lavalink node available; check for davey
                    try:
                        import davey  # type: ignore
                        davey_available = True
                    except Exception:
                        davey_available = False
                    if not davey_available:
                        await ctx.send('No Lavalink node and local voice backend not installed. Install `davey` or configure Lavalink.')
                        return
                    voice_client = await ctx.author.voice.channel.connect()
            else:
                try:
                    import davey  # type: ignore
                    davey_available = True
                except Exception:
                    davey_available = False
                if not davey_available:
                    await ctx.send('Voice not supported: install `davey` for local voice or set up Lavalink and wavelink.')
                    return
                voice_client = await ctx.author.voice.channel.connect()

        # Attempt to use Lavalink if available
        if WAVELINK_AVAILABLE:
            try:
                node = wavelink.Pool.get_node()
            except Exception:
                node = None

            if node:
                try:
                    tracks = await wavelink.Pool.fetch_tracks(search_query, node=node)
                except Exception as e:
                    logger.debug('Wavelink track fetch failed: %s', e)
                    tracks = None

                if tracks and hasattr(tracks, 'tracks') and tracks.tracks:
                    track = tracks.tracks[0]
                elif isinstance(tracks, list) and tracks:
                    track = tracks[0]
                else:
                    track = None

                if track:
                    # get or create player via node; fallback to local if _safe_play fails
                    try:
                        player = node.get_player(ctx.guild.id)
                    except Exception:
                        player = None
                    # if a player exists and is playing, enqueue the track for that guild
                    try:
                        playing = False
                        if player:
                            if hasattr(player, 'is_playing') and callable(player.is_playing):
                                try:
                                    playing = player.is_playing()
                                except Exception:
                                    playing = getattr(player, 'current', None) is not None
                            else:
                                playing = getattr(player, 'current', None) is not None
                        if playing:
                            q = QUEUES.setdefault(ctx.guild.id, {'items': [], 'now': None})
                            q['items'].append({'type': 'wavelink', 'track': track, 'title': getattr(track, 'title', str(track)), 'requester': ctx.author})
                            return await ctx.send(f'Queued: {getattr(track, "title", str(track))} (position {len(q["items"])})')

                        played = False
                        if player:
                            played = await _safe_play(player, track, ctx)
                        if played:
                            QUEUES.setdefault(ctx.guild.id, {'items': [], 'now': None})['now'] = {'type': 'wavelink', 'track': track, 'title': getattr(track, 'title', str(track)), 'requester': ctx.author}
                            return await ctx.send(f'Now playing: {getattr(track, "title", str(track))}')
                    except Exception:
                        logger.exception('Error handling wavelink play/queue')

        # If we reach here, either wavelink unavailable or playing via wavelink failed. Try yt-dlp -> local FFmpeg playback.
        if _is_url(query) and YTDL_AVAILABLE:
            stream_url, title = await _extract_stream_url(query)
        else:
            # If it's a search query, try yt-dlp search
            if YTDL_AVAILABLE:
                stream_url, title = await _extract_stream_url(f'ytsearch:{query}')
            else:
                stream_url, title = None, None

        if stream_url:
            try:
                # If something is already playing locally, enqueue
                if voice_client.is_playing():
                    q = QUEUES.setdefault(ctx.guild.id, {'items': [], 'now': None})
                    q['items'].append({'type': 'local', 'title': title or query, 'url': stream_url, 'requester': ctx.author})
                    return await ctx.send(f'Queued: {title or query} (position {len(q["items"])})')

                source = FFmpegPCMAudio(stream_url, before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5')

                def _after_play(err):
                    if err:
                        logger.exception('Playback error: %s', err)
                    # schedule next track if any
                    async def _play_next():
                        q = QUEUES.setdefault(ctx.guild.id, {'items': [], 'now': None})
                        if q['items']:
                            next_item = q['items'].pop(0)
                            try:
                                src = FFmpegPCMAudio(next_item['url'], before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5')
                                vc = ctx.guild.voice_client
                                if vc:
                                    vc.play(src, after=lambda e: asyncio.create_task(_play_next()))
                                    q['now'] = next_item
                                    try:
                                        coro = ctx.channel.send(f"Now playing: {next_item['title']}")
                                        asyncio.create_task(coro)
                                    except Exception:
                                        pass
                            except Exception as e:
                                logger.exception('Failed to play queued track: %s', e)

                    try:
                        asyncio.create_task(_play_next())
                    except Exception:
                        pass

                voice_client.play(source, after=lambda e: asyncio.create_task(_play_next_for_guild(ctx.guild.id, ctx.channel)))
                QUEUES.setdefault(ctx.guild.id, {'items': [], 'now': None})['now'] = {'type': 'local', 'title': title or query, 'url': stream_url, 'requester': ctx.author}
                return await ctx.send(f'Now playing: {title or query}')
            except Exception as e:
                logger.exception('Local playback failed: %s', e)
                return await ctx.send('Failed to play track locally.')

        await ctx.send('No tracks found for your query.')

    @bot.command(name='queue')
    async def queue_cmd(ctx: commands.Context):
        q = QUEUES.get(ctx.guild.id)
        if not q or (not q.get('items') and not q.get('now')):
            return await ctx.send('Queue is empty.')
        lines = []
        if q.get('now'):
            lines.append(f"Now: {q['now'].get('title')}")
        for i, item in enumerate(q.get('items', []), start=1):
            lines.append(f"{i}. {item.get('title')}")
        await ctx.send('\n'.join(lines))

    @bot.command(name='skip')
    async def skip(ctx: commands.Context):
        # Handle skip for both Lavalink (wavelink) and local voice client
        guild_id = ctx.guild.id
        # Try wavelink player first
        if WAVELINK_AVAILABLE:
            try:
                node = None
                try:
                    node = wavelink.Pool.get_node()
                except Exception:
                    node = None
                if node:
                    try:
                        player = node.get_player(guild_id)
                    except Exception:
                        player = None
                    if player and (getattr(player, 'is_playing', lambda: False)() or getattr(player, 'current', None)):
                        try:
                            await player.stop()
                            return await ctx.send('Skipped current track.')
                        except Exception:
                            try:
                                player.stop()
                                return await ctx.send('Skipped current track.')
                            except Exception:
                                logger.exception('Failed to stop wavelink player on skip')
            except Exception:
                logger.exception('Error while attempting to skip wavelink track')

        # Fallback to local VoiceClient
        vc = ctx.guild.voice_client
        if not vc:
            return await ctx.send('Not connected.')
        try:
            # If playing or paused, stop to trigger next
            playing = False
            try:
                playing = vc.is_playing()
            except Exception:
                playing = False
            if playing or getattr(vc, 'is_paused', lambda: False)():
                try:
                    vc.stop()
                except Exception:
                    pass
                return await ctx.send('Skipped current track.')
        except Exception:
            logger.exception('Error skipping local playback')

        # If nothing actively playing, but queue has items, start next
        q = QUEUES.get(guild_id)
        if q and q.get('items'):
            next_item = q['items'].pop(0)
            try:
                if next_item.get('type') == 'local':
                    src = FFmpegPCMAudio(next_item['url'], before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5')
                    vc.play(src, after=lambda e: asyncio.create_task(_play_next_for_guild(guild_id, ctx.channel)))
                    q['now'] = next_item
                    return await ctx.send(f'Now playing: {next_item.get("title")}')
                elif next_item.get('type') == 'wavelink' and WAVELINK_AVAILABLE:
                    try:
                        node = wavelink.Pool.get_node()
                    except Exception:
                        node = None
                    if node:
                        player = node.get_player(guild_id)
                        try:
                            await player.play(next_item['track'])
                            q['now'] = next_item
                            return await ctx.send(f'Now playing: {next_item.get("title")}')
                        except Exception:
                            logger.exception('Failed to play queued wavelink track on skip')
            except Exception:
                logger.exception('Failed to start next queued item on skip')

        return await ctx.send('Nothing is playing.')

    @bot.command(name='stop')
    async def stop_cmd(ctx: commands.Context):
        vc = ctx.guild.voice_client
        if not vc:
            return await ctx.send('Not connected.')
        try:
            vc.stop()
        except Exception:
            pass
        QUEUES.pop(ctx.guild.id, None)
        await ctx.send('Stopped playback and cleared queue.')

    @bot.command(name='pause')
    async def pause_cmd(ctx: commands.Context):
        guild_id = ctx.guild.id
        # Try pausing a Wavelink player first
        if WAVELINK_AVAILABLE:
            try:
                node = None
                try:
                    node = wavelink.Pool.get_node()
                except Exception:
                    node = None
                if node:
                    try:
                        player = node.get_player(guild_id)
                    except Exception:
                        player = None
                    if player and (getattr(player, 'is_playing', lambda: False)() or getattr(player, 'current', None)):
                        try:
                            await player.pause()
                            return await ctx.send('Paused.')
                        except Exception:
                            try:
                                await player.set_pause(True)
                                return await ctx.send('Paused.')
                            except Exception:
                                try:
                                    player.pause()
                                    return await ctx.send('Paused.')
                                except Exception:
                                    logger.exception('Failed to pause wavelink player')
            except Exception:
                logger.exception('Error while attempting to pause wavelink player')

        # Fallback to local VoiceClient
        vc = ctx.guild.voice_client
        if not vc:
            return await ctx.send('Not connected.')
        try:
            if hasattr(vc, 'pause'):
                vc.pause()
                return await ctx.send('Paused.')
        except Exception:
            logger.exception('Error pausing local voice client')
        await ctx.send('Unable to pause.')

    @bot.command(name='resume')
    async def resume_cmd(ctx: commands.Context):
        guild_id = ctx.guild.id
        # Try resuming a Wavelink player first
        if WAVELINK_AVAILABLE:
            try:
                node = None
                try:
                    node = wavelink.Pool.get_node()
                except Exception:
                    node = None
                if node:
                    try:
                        player = node.get_player(guild_id)
                    except Exception:
                        player = None
                    if player and getattr(player, 'current', None):
                        try:
                            await player.resume()
                            return await ctx.send('Resumed.')
                        except Exception:
                            try:
                                await player.set_pause(False)
                                return await ctx.send('Resumed.')
                            except Exception:
                                try:
                                    player.resume()
                                    return await ctx.send('Resumed.')
                                except Exception:
                                    logger.exception('Failed to resume wavelink player')
            except Exception:
                logger.exception('Error while attempting to resume wavelink player')

        # Fallback to local VoiceClient
        vc = ctx.guild.voice_client
        if not vc:
            return await ctx.send('Not connected.')
        try:
            if hasattr(vc, 'resume'):
                vc.resume()
                return await ctx.send('Resumed.')
        except Exception:
            logger.exception('Error resuming local voice client')
        await ctx.send('Unable to resume.')

    @bot.command(name='nowplaying', aliases=['np'])
    async def nowplaying_cmd(ctx: commands.Context):
        q = QUEUES.get(ctx.guild.id)
        if not q or not q.get('now'):
            return await ctx.send('Nothing is playing.')
        now = q['now']
        await ctx.send(f"Now playing: {now.get('title')}")

    @bot.command(name='leave')
    async def leave_cmd(ctx: commands.Context):
        vc = ctx.guild.voice_client
        if not vc:
            return await ctx.send('Not connected.')
        try:
            await vc.disconnect()
        except Exception:
            pass
        QUEUES.pop(ctx.guild.id, None)
        await ctx.send('Left voice channel.')