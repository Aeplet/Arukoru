import discord
import sys
from discord.ext import commands
from discord import app_commands, TextChannel
from utils.channels import get_log_channel, get_honeypot_channel
from utils.enums import ActionType, LogChannelType
from utils.helpers import post_action_log

python_version = sys.version.split()[0]

class Extras(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.guild_only()
    @app_commands.command(name="member-count", description="Get the member count for the server")
    async def member_count_command(self, interaction: discord.Interaction):
        guild = interaction.guild # timesave
        await interaction.response.send_message(f"{guild.name} has {guild.member_count:,} members!", ephemeral=True)
    
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    @app_commands.describe(channel="The channel to send the message in, if not the current channel", message="The message to send")
    @app_commands.command(name="speak", description="Send a message as the bot")
    async def speak_command(self, interaction: discord.Interaction, message: app_commands.Range[str,1, 2000], channel: discord.TextChannel = None):
        if channel == None:
            channel = interaction.channel
        try:
            await channel.send(message)
            await interaction.response.send_message(f"Message sent to channel {channel.mention}!", ephemeral=True) # ideal to respond to the interaction or else we might have issues
            await post_action_log(message_author=interaction.user, action=ActionType.Speak, message_content=f"{message}", channel=await get_log_channel(guild=interaction.guild, log_channel_type=LogChannelType.ModLogs), color=discord.Color.red())
            return
        except discord.Forbidden:
            await interaction.response.send_message(f"I do not have permission to send messages in this channel.", ephemeral=True)

async def setup(bot):
    await bot.add_cog(Extras(bot))
