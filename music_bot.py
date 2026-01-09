import asyncio
import os
from telethon import TelegramClient, events, Button
from pytgcalls import PyTgCalls
from pytgcalls.types import AudioPiped, Update
from pytgcalls.exceptions import GroupCallNotFound
import yt_dlp
import aiohttp
import aiofiles

# ============= CONFIGURATION =============
API_ID = 26322063
API_HASH = '9ca2432bd7ec8abd9db3ca0df9953c9a'
BOT_TOKEN = '8173715754:AAFgvvDsO8RO6odwPBz_iJaFHyhiPjD-lFw'
SESSION_STRING = '1BVtsOL8Bu3ao1xq4up3mLQ0s7IdIQktumgKmzEO4eREYNj5ddYWYeuW1LziJONw_cQvh4GmSRXmD8shEqtp8Asy3CrWaqJTuUTfanD2AbkXFIc9diSFqsdFyj_qpr5hR5jOGunA6prJwKrhc7gntUHMv7K7qGpvS1HidbBQsUCUso7rHVc_L1etVPhmmd42uRbL9br4-BmmwmsfgJkyl6fmD5FXB3nEH2PW5WRCTLVpkKHk6yvCCT1FPa4htGOy_FDLNPfo-vbgnogV0NoZ5eniaVpnR-3APmWqOVhJes_rJtVs1ziEcRJj3DW3KWBVWrptMcIK2WxMEXafw_OYhTl4AqXdygXU'
SUDOERS = [6706339744]  # Your user ID

# ============= INITIALIZE CLIENTS =============
bot = TelegramClient('bot', API_ID, API_HASH).start(bot_token=BOT_TOKEN)
userbot = TelegramClient('userbot', API_ID, API_HASH)
call_py = PyTgCalls(userbot)

# ============= GLOBAL VARIABLES =============
queues = {}  # {chat_id: [{'title': ..., 'url': ..., 'requester': ...}, ...]}
now_playing = {}  # {chat_id: {'title': ..., 'requester': ...}}

# ============= YOUTUBE DOWNLOAD =============
async def download_song(query):
    """Download audio from YouTube"""
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': 'downloads/%(id)s.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'extractaudio': True,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            if query.startswith('http'):
                info = ydl.extract_info(query, download=True)
            else:
                info = ydl.extract_info(f"ytsearch:{query}", download=True)
                info = info['entries'][0]
            
            file_path = f"downloads/{info['id']}.mp3"
            return {
                'title': info['title'],
                'duration': info.get('duration', 0),
                'url': info['webpage_url'],
                'file': file_path
            }
    except Exception as e:
        print(f"Download error: {e}")
        return None

# ============= QUEUE MANAGEMENT =============
def add_to_queue(chat_id, song_info):
    """Add song to queue"""
    if chat_id not in queues:
        queues[chat_id] = []
    queues[chat_id].append(song_info)

def get_queue(chat_id):
    """Get current queue"""
    return queues.get(chat_id, [])

def clear_queue(chat_id):
    """Clear queue"""
    if chat_id in queues:
        queues[chat_id] = []
    if chat_id in now_playing:
        del now_playing[chat_id]

# ============= PLAYBACK FUNCTIONS =============
async def play_song(chat_id, song_info):
    """Start playing a song"""
    try:
        await call_py.play(
            chat_id,
            AudioPiped(song_info['file'])
        )
        now_playing[chat_id] = song_info
        return True
    except Exception as e:
        print(f"Playback error: {e}")
        return False

async def skip_song(chat_id):
    """Skip current song and play next"""
    queue = get_queue(chat_id)
    if queue:
        next_song = queue.pop(0)
        await play_song(chat_id, next_song)
        return next_song
    else:
        await call_py.leave_call(chat_id)
        clear_queue(chat_id)
        return None

# ============= BOT COMMANDS =============
@bot.on(events.NewMessage(pattern='/start'))
async def start_handler(event):
    """Start command"""
    await event.reply(
        "🎵 **Music Bot Started!**"
        "**Commands:**"
        "• `/play [song name or link]` - Play a song"
        "• `/pause` - Pause playback"
        "• `/resume` - Resume playback"
        "• `/skip` - Skip current song"
        "• `/stop` - Stop and clear queue"
        "• `/queue` - Show current queue"
        "• `/current` - Show now playing"
    )

@bot.on(events.NewMessage(pattern=r'/play (.+)'))
async def play_handler(event):
    """Play command"""
    if event.is_private:
        await event.reply("⚠️ This command only works in groups with voice chat!")
        return
    
    query = event.pattern_match.group(1)
    chat_id = event.chat_id
    requester = await event.get_sender()
    
    status_msg = await event.reply("🔍 Searching...")
    
    # Download song
    song_info = await download_song(query)
    if not song_info:
        await status_msg.edit("❌ Could not find the song!")
        return
    
    song_info['requester'] = requester.first_name
    
    # Check if already playing
    try:
        is_playing = await call_py.get_call(chat_id)
    except GroupCallNotFound:
        is_playing = None
    
    if is_playing:
        # Add to queue
        add_to_queue(chat_id, song_info)
        position = len(get_queue(chat_id))
        await status_msg.edit(
            f"📝 **Added to Queue #{position}**"
            f"🎵 **{song_info['title']}**"
            f"👤 Requested by: {requester.first_name}"
        )
    else:
        # Play immediately
        success = await play_song(chat_id, song_info)
        if success:
            await status_msg.edit(
                f"▶️ **Now Playing**"
                f"🎵 **{song_info['title']}**"
                f"👤 Requested by: {requester.first_name}"
            )
        else:
            await status_msg.edit("❌ Failed to start playback!")

@bot.on(events.NewMessage(pattern='/pause'))
async def pause_handler(event):
    """Pause command"""
    chat_id = event.chat_id
    try:
        await call_py.pause_stream(chat_id)
        await event.reply("⏸ **Paused!**")
    except Exception as e:
        await event.reply(f"❌ Error: {str(e)}")

@bot.on(events.NewMessage(pattern='/resume'))
async def resume_handler(event):
    """Resume command"""
    chat_id = event.chat_id
    try:
        await call_py.resume_stream(chat_id)
        await event.reply("▶️ **Resumed!**")
    except Exception as e:
        await event.reply(f"❌ Error: {str(e)}")

@bot.on(events.NewMessage(pattern='/skip'))
async def skip_handler(event):
    """Skip command"""
    chat_id = event.chat_id
    next_song = await skip_song(chat_id)
    
    if next_song:
        await event.reply(
            f"⏭ **Skipped!**"
            f"▶️ **Now Playing:**"
            f"🎵 {next_song['title']}"
        )
    else:
        await event.reply("⏭ **Skipped!** Queue is empty.")

@bot.on(events.NewMessage(pattern='/stop'))
async def stop_handler(event):
    """Stop command"""
    chat_id = event.chat_id
    try:
        await call_py.leave_call(chat_id)
        clear_queue(chat_id)
        await event.reply("⏹ **Stopped and cleared queue!**")
    except Exception as e:
        await event.reply(f"❌ Error: {str(e)}")

@bot.on(events.NewMessage(pattern='/queue'))
async def queue_handler(event):
    """Queue command"""
    chat_id = event.chat_id
    queue = get_queue(chat_id)
    
    if not queue:
        await event.reply("📝 **Queue is empty!**")
        return
    
    queue_text = "📝 **Current Queue:**"
    for i, song in enumerate(queue, 1):
        queue_text += f"{i}. {song['title']}   👤 {song['requester']}"
    
    await event.reply(queue_text)

@bot.on(events.NewMessage(pattern='/current'))
async def current_handler(event):
    """Current song command"""
    chat_id = event.chat_id
    current = now_playing.get(chat_id)
    
    if current:
        await event.reply(
            f"▶️ **Now Playing:**"
            f"🎵 {current['title']}"
            f"👤 Requested by: {current['requester']}"
        )
    else:
        await event.reply("❌ Nothing is playing!")

# ============= STREAM ENDED HANDLER =============
@call_py.on_stream_end()
async def on_stream_end(client: PyTgCalls, update: Update):
    """Auto-play next song when current ends"""
    chat_id = update.chat_id
    await skip_song(chat_id)

# ============= MAIN =============
async def main():
    """Start the bot"""
    # Create downloads folder
    os.makedirs('downloads', exist_ok=True)
    
    # Start userbot
    await userbot.start()
    print("✅ Userbot started!")
    
    # Start call client
    await call_py.start()
    print("✅ PyTgCalls started!")
    
    # Get bot info
    me = await bot.get_me()
    print(f"✅ Bot started: @{me.username}")
    print("🎵 Music bot is ready!")
    
    # Keep running
    await bot.run_until_disconnected()

if __name__ == '__main__':
    asyncio.run(main())
