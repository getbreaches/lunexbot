Lavalink / Music Setup
======================

This project supports Lavalink-based music playback. You provided a public Lavalink node; follow these steps to enable music commands.

1) Requirements (bot-side)
   - Install Python dependency: `wavelink` (already added to `requirements.txt`).
     ```bash
     python -m pip install -r requirements.txt
     ```

2) Lavalink node
   - You already have a provider with the following details:

     Host : lavalink.jirayu.net
     Port : 13592
     Password : youshallnotpass
     Secure : false

   - Alternatively you can self-host Lavalink (Java 11+, download Lavalink jar).

3) Environment
   - Add the following variables to your `.env` (or export in environment):

     LAVALINK_HOST=lavalink.jirayu.net
     LAVALINK_PORT=13592
     LAVALINK_PASSWORD=youshallnotpass
     LAVALINK_SECURE=0

4) Bot permissions
   - Ensure the bot has `Connect` and `Speak` permissions in voice channels.

5) Next steps
   - I can now implement a `bot/commands/music.py` module that connects to the Lavalink node and exposes `join`, `play`, `pause`, `resume`, `stop`, `skip`, and `queue` commands.
   - Tell me to proceed and I will add the implementation using `wavelink` and wire up node connection in `bot/main.py`.

Notes
-----
- Using a public/proxied Lavalink removes local CPU load and yt-dlp requirements on the bot. The node handles streaming and format conversion.
- If you prefer direct streaming (no Lavalink), I can implement `yt-dlp` + `ffmpeg` approach instead.
