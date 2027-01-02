import discord
from discord import app_commands
from discord.utils import format_dt
from dataclasses import dataclass

from constants import BOT_DEVELOPERS, KILLBOX_DELETE_MESSAGE_SECONDS
from utils.enums import ActionType, ServerAction, MessageLog, LogChannelType, ServerJoinLog
import utils.database as database

@dataclass
class GuildRestriction():
    restriction_type_id: int
    guild_id: int
    restriction_name: str
    restriction_role_id: int

@dataclass
class UserRestriction():
    restriction_id: int # the type of GuildRestriction
    issuer_id: int # mod who applied the restriction
    reason: str | None
    user_id: int
    restriction_type: int # value of GuildRestriction
    guild_id: int

@dataclass
class TimedBan():
    timed_ban_entry_id: int
    guild_id: int
    user_id: int
    unban_unix_timestamp: int

class AppNotBotDeveloper(app_commands.CheckFailure):
    message: str

class AppNotStaffCheck(app_commands.CheckFailure):
    message: str

class DateOrTimeToSecondsConverter:
    @staticmethod
    def parse(value: str) -> int:
        units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
        total_seconds = 0
        
        for token in value.lower().split():
            unit = token[-1]
            if unit not in units:
                raise ValueError("Invalid time unit")
                
            amount = int(token[:-1])
            total_seconds += amount * units[unit]
            
        return total_seconds

class DurationTransformer(app_commands.Transformer):
    async def transform(self, interaction, value: str) -> int:
        return DateOrTimeToSecondsConverter.parse(value)

def get_string_by_action_type(actionType: ActionType) -> str:
    match actionType:
        case ActionType.Ban:
            return "Banned"
        case ActionType.Kick:
            return "Kicked"
        case ActionType.MessagePurge:
            return "Purged Messages"
        case ActionType.ScamKick:
            return "Scamkicked"
        case ActionType.Unban:
            return "Unbanned"
        case ActionType.Timeout:
            return "Timed Out"
        case ActionType.TimeoutRemoval:
            return "Timeout Removed"
        case ActionType.Warn:
            return "Warned"
        case ActionType.WarnRemove:
            return "Warn Removed"
        case ActionType.AddedRestrictionToGuild:
            return "Added Restriction To Server"
        case ActionType.RemovedRestrictionFromGuild:
            return "Removed Restriction From Server"
        case ActionType.RemoveRestrictionFromUser:
            return "Removed Restriction From User"
        case ActionType.ApplyRestrictionToUser:
            return "Applied Restriction to User"
        case ActionType.Speak:
            return "used /speak"
        case _:
            return "(Unknown Action Type)"

def get_string_by_server_action(serverAction: ServerAction) -> str:
    match serverAction:
        case ServerAction.Join:
            return "Member Joined"
        case ServerAction.Leave:
            return "Member Left"
        case ServerAction.Ban:
            return "Member Banned"
        case ServerAction.Unban:
            return "Member Unbanned"
        case ServerAction.KillboxTrigger:
            return "Member Triggered Killbox"
        case _:
            return "(Unknown Action Type)"

def get_string_by_message_log(messageLog: MessageLog) -> str:
    match messageLog:
        case MessageLog.Delete:
            return "Message Deleted"
        case MessageLog.Edit:
            return "Message Edited"
        case _:
            return "(Unknown Action Type)"

def get_string_by_server_join_log(serverJoinLog: ServerJoinLog) -> str:
    match serverJoinLog:
        case ServerJoinLog.Join:
            return "Server Joined"
        case ServerJoinLog.Leave:
            return "Server Left"
        case _:
            return "(Unknown Action Type)"

def is_bot_developer_app_check():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.user.id in BOT_DEVELOPERS:
            return True
        raise AppNotBotDeveloper("You are not a bot developer, and therefore can't use this command.")
    return app_commands.check(predicate)

def is_staff(member: discord.Member):
    if isinstance(member, discord.Member):
        if member.guild_permissions.moderate_members:
            return True
    return False

# this should *only* be used when we use  something like check_staff_target or check_top_role_target (responding in a different function)
# (or for commands that can take more than 3 seconds to execute)
# message is now first so it's easiest to put as pos arg if ever needed
async def helper_respond_to_interaction(message: str, interaction: discord.Interaction, ephemeral: bool = False):
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=ephemeral)
    else:
        await interaction.response.send_message(message, ephemeral=ephemeral)

async def check_staff_target(interaction: discord.Interaction, user: discord.User):
    if isinstance(user, discord.Member):
        if user.guild_permissions.moderate_members:
            await helper_respond_to_interaction(interaction=interaction, message="You cannot perform this action on this user.", ephemeral=True)
            return True
    return False

async def check_top_role_target(interaction: discord.Interaction, author: discord.User, target: discord.User):
    if isinstance(target, discord.Member) and isinstance(author, discord.Member):
        if author.id == interaction.guild.owner.id:
            return False # allow owners to be immune
        if target.id == interaction.guild.owner.id:
            await helper_respond_to_interaction(interaction=interaction, message=f"I can't perform this action, as {target.mention} owns the server.")
            return True
        if author.top_role <= target.top_role:
            await helper_respond_to_interaction(interaction=interaction, message=f"I cannot perform this action, as {target.mention} is higher or equal to you in the role hierarchy.")
            return True
    return False

async def post_honeypot_log(user: discord.User, reason: str, channel: discord.TextChannel = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"Member Triggered Honeypot"
    )
    embed.add_field(name="User", value=f"{user.mention} (`{user}`) (`{user.id}`)", inline=True) 
    embed.add_field(name="Reason", value=reason)
    embed.set_thumbnail(url=user.display_avatar.url)

    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def handle_honeypot_action(user: discord.User, guild: discord.Guild, reason: str, log_channel: discord.TextChannel): # reason is string because I'm lazy :)
    if is_staff(member=user): # staff are immune
        return
    try:
        await guild.ban(user, reason="Triggered honeypot, banning to purge messages", delete_message_seconds=KILLBOX_DELETE_MESSAGE_SECONDS)
        await guild.unban(user, reason="Triggered honeypot, unbanning after purging messages")
        await post_honeypot_log(user=user, channel=log_channel, reason=reason)
    except discord.Forbidden:
        pass

async def post_action_log(action: ActionType, channel: discord.TextChannel = None, author: discord.User = None, reason: str = None, message_content: str = None, message_author: discord.User = None, target: discord.User = None, color: discord.Color = None, note: str = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"Member {get_string_by_action_type(action)}",
        color=color
    )

    if target is not None:
        embed.add_field(name="User", value=f"{target.mention} (`{target}`) (`{target.id}`)", inline=True) 
        embed.set_thumbnail(url=target.display_avatar.url)
    if message_author is not None:
        embed.add_field(name="Message Author", value=f"{message_author.mention} (`{message_author}`) (`{message_author.id}`)", inline=True)
    if author is not None:
        embed.add_field(name="Author", value=f"{author.mention} (`{author}`) (`{author.id}`)", inline=True)    
    if message_content is not None:
        embed.add_field(name="Message Content", value=message_content)
    if note is not None:
        embed.add_field(name="Note", value=note)
    embed.add_field(name="Reason", value=reason)
    
    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def post_member_update_log(target: discord.User, updated_field: str, old_value: str, new_value: str, channel: discord.TextChannel = None, note: str = None, color: discord.Color = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"Member Update",
        description=f"{updated_field} Updated",
        color=color
    )

    embed.add_field(name="User", value=f"{target.mention} (`{target}`) (`{target.id}`)", inline=True) 
    embed.set_thumbnail(url=target.display_avatar.url)

    embed.add_field(name="Old Value", value=old_value, inline=True)
    embed.add_field(name="New Value", value=new_value, inline=True)

    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def post_member_role_update(target: discord.User, updated_role: str, added: bool, channel: discord.TextChannel = None, note: str = None, color: discord.Color = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"Member Role Update",
        description=f"Roles Updated",
        color=color
    )

    embed.add_field(name="User", value=f"{target.mention} (`{target}`) (`{target.id}`)", inline=True) 
    embed.set_thumbnail(url=target.display_avatar.url)
    field_name = "Roles Added" if added else "Roles Removed"
    embed.add_field(name=field_name, value=updated_role, inline=True)

    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def post_server_log(serverAction: ServerAction, channel: discord.TextChannel = None, target: discord.User = None, note: str = None, color: discord.Color = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"{get_string_by_server_action(serverAction)}",
        color=color
    )
    
    if target is not None:
        embed.add_field(name="User", value=f"{target.mention} (`{target}`) (`{target.id}`)", inline=True) 
        embed.set_thumbnail(url=target.display_avatar.url)

    embed.add_field(name="Note", value=note)

    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def post_server_join_log(serverJoinLog: ServerJoinLog, guild: discord.Guild, channel: discord.TextChannel = None, note: str = None):
    if channel == None:
        return
    
    embed = discord.Embed(
        title=f"{get_string_by_server_join_log(serverJoinLog)}"
    )

    embed.add_field(name="Guild", value=f"`{guild.name}` (`{guild.id}`)", inline=False)
    embed.add_field(name="Member Count", value=str(guild.member_count), inline=False)
    embed.add_field(name="Owner", value=f"{guild.owner.mention} (`{guild.owner}`) (`{guild.owner.id}`)", inline=False)
    embed.add_field(name="Note", value=note)
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)

    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def post_timed_unban_log(user_id: int, channel: discord.TextChannel | discord.VoiceChannel = None, color: discord.Color = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"Timed Ban Expired",
        color=color
    )

    embed.add_field(name="User ID", value=user_id, inline=True)

    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def post_message_log(messageLog: MessageLog, color: discord.Color, message: discord.Message, new_message: discord.Message = None, note: str = None, channel: discord.TextChannel = None):
    if channel == None:
        return
    embed = discord.Embed(
        title=f"{get_string_by_message_log(messageLog)}",
        color=color
    )

    author = message.author

    embed.add_field(name="Author", value=f"{author.mention} (`{author}`) (`{author.id}`)", inline=False)
    
    if not new_message:
        embed.add_field(name="Message Content", value=f"{message.content}", inline=False)
    else:
        embed.add_field(name="Old Message Content", value=f"{message.content}", inline=True)
        embed.add_field(name="New Message Content", value=f"{new_message.content}", inline=True)
    
    embed.add_field(name="Message Date", value=format_dt(message.created_at), inline=False)

    embed.add_field(name="Message Channel", value=message.channel.mention, inline=True)
    embed.add_field(name="Message Link", value=f"[Jump to message]({message.jump_url})", inline=True)
    embed.add_field(name="Message ID", value=f"`{message.id}`", inline=True)
    try:
        await channel.send(embeds=[embed])
    except discord.Forbidden:
        pass # we should probably do something more... idk how to tell them

async def safe_message_delete(message: discord.Message):
    if message.guild is None:
        return # safety
    if not message.channel.permissions_for(message.guild.me).manage_messages:
        return
    try:
        await message.delete()
    except discord.Forbidden:
        pass

# discord.Member because if we only have a discord.User object, we might run into some issues
async def send_dm_message(member: discord.Member, guild: discord.Guild, embeds: list[discord.Embed] = None):
    if member.bot:
        return
    try:
        member = guild.get_member(member.id) or await guild.fetch_member(member.id)
        await member.send(embeds=[e for e in (embeds or []) if e]) # looks weird lol
    except (discord.NotFound, discord.Forbidden):
        pass

async def handle_warn_automated_action(user: discord.User, guild: discord.Guild, warn_count: int):
    return # temporarily disable this feature, because it is not configurable yet. to re-enable, just comment out the return
    if warn_count >= 5:
        try:
            await guild.ban(user, reason="Reached 5+ warnings", delete_message_seconds=0)
        except discord.Forbidden:
            pass
        except discord.NotFound:
            pass
        return
    elif warn_count >= 3:
        try:
            await guild.kick(user, reason=f"Reached {warn_count} warnings")
        except discord.Forbidden:
            pass
        except discord.NotFound:
            pass
        return
    return

# rare case of using a direct user id, no point of the full User object here
async def get_user_warning_count(user_id: int, guild_id: int):
    warn_count = (await database.fetch_one(query="SELECT COUNT(*) FROM warnings WHERE user_id = ? AND guild_id = ?", parameters=(user_id, guild_id,)))[0] or 0
    return warn_count

async def get_all_user_warnings(user_id: int, guild_id: int):
    warnings = await database.fetch_all(query="SELECT * from warnings WHERE user_id = ? AND guild_id = ?", parameters=(user_id, guild_id,))
    return warnings

async def get_latest_user_warning(user_id: int, guild_id: int):
    warning = await database.fetch_one(query="SELECT * FROM warnings WHERE user_id = ? AND guild_id = ? ORDER BY warn_id DESC LIMIT 1", parameters=(user_id, guild_id,))
    return warning

async def does_warn_exist(warn_id: int):
    result = await database.fetch_one(query="SELECT 1 FROM warnings WHERE warn_id = ? LIMIT 1", parameters=(warn_id,))
    return result is not None

async def get_guild_id_from_warn_id(warn_id: int):
    result = await database.fetch_one(query="SELECT guild_id FROM warnings WHERE warn_id = ?", parameters=(warn_id,))
    return result[0] if result else None

# same thing here, we only need the guild id
async def is_guild_invite_whitelisted(guild_id: int, whitelisted_in_guild_id: int):
    result = await database.fetch_one(query="SELECT 1 FROM whitelisted_guilds WHERE guild_id = ? AND guild_whitelisted_in = ? LIMIT 1", parameters=(guild_id, whitelisted_in_guild_id))
    return result is not None

async def is_guild_allowed(guild_id: int):
    result = await database.fetch_one(query="SELECT 1 FROM allowed_guilds WHERE guild_id = ? LIMIT 1", parameters=(guild_id,))
    return result is not None

async def get_log_channel_from_database(guild_id: int, log_channel_type: LogChannelType):
    result = await database.fetch_one(query="SELECT channel_id FROM server_log_channels WHERE guild_id = ? AND log_channel_type = ?", parameters=(guild_id, log_channel_type.value,))
    return result[0] if result else None 

async def get_honeypot_channel_from_database(guild_id: int):
    result = await database.fetch_one(query="SELECT honeypot_channel_id FROM honeypot_channels WHERE guild_id = ?", parameters=(guild_id,))
    return result[0] if result else None

async def get_appeal_instructions_for_server(guild_id: int):
    result = await database.fetch_one(query="SELECT appeal_instructions_text FROM appeal_instructions WHERE guild_id = ?", parameters=(guild_id,))
    return result[0] if result else None

# restriction helper functions
async def check_guild_restriction_exists_by_name(name: str, guild_id: int):
    result = await database.fetch_one(query="SELECT 1 FROM guild_restrictions WHERE guild_id = ? AND restriction_name = ? LIMIT 1", parameters=(guild_id, name,))
    return result is not None

async def check_guild_restriction_exists_by_role(role_id: int):
    result = await database.fetch_one(query="SELECT 1 FROM guild_restrictions WHERE restriction_role_id = ?", parameters=(role_id,))
    return result is not None

async def get_guild_restriction_type_id_by_name(name: str, guild_id: int):
    result = await database.fetch_one(query="SELECT restriction_type_id FROM guild_restrictions WHERE guild_id = ? AND restriction_name = ?", parameters=(guild_id, name,))
    return result[0] if result else None

# needs a full guild object here to use get_role/fetch_role
async def get_role_for_restriction_type_by_name(name: str, guild: discord.Guild) -> discord.Role | None:
    result = await database.fetch_one(query="SELECT restriction_role_id FROM guild_restrictions WHERE guild_id = ? AND restriction_name = ?", parameters=(guild.id, name,))
    if result[0] is not None:
        try:
            role = guild.get_role(result[0]) or await guild.fetch_role(result[0])
            if role:
                return role
        # log these for now at least
        except discord.Forbidden as e:
            print(str(e))
        except discord.HTTPException:
            print(str(e))
    else:
        return None

# needs a full guild object here to use get_role/fetch_role
# long function name damn
async def get_role_for_restriction_type_by_restriction_type_id(restriction_type_id: int, guild: discord.Guild) -> discord.Role | None:
    result = await database.fetch_one(query="SELECT restriction_role_id FROM guild_restrictions WHERE guild_id = ? AND restriction_type_id = ?", parameters=(guild.id, restriction_type_id,))
    if result[0] is not None:
        try:
            role = guild.get_role(result[0]) or await guild.fetch_role(result[0])
            if role:
                return role
        # log these for now at least
        except discord.Forbidden as e:
            print(str(e))
        except discord.HTTPException:
            print(str(e))
    else:
        return None

async def user_has_restriction(guild_id: int, restriction_type_id: int, user_id: int) -> bool:
    result = await database.fetch_one(query="SELECT 1 FROM user_restrictions WHERE guild_id = ? AND restriction_type = ? AND user_id = ? LIMIT 1", parameters=(guild_id, restriction_type_id, user_id,))
    return result is not None

async def get_all_user_restrictions_for_guild(user_id: int, guild_id: int):
    restrictions = await database.fetch_all(query="SELECT * from user_restrictions WHERE user_id = ? AND guild_id = ?", parameters=(user_id, guild_id,))
    return restrictions

# 25 limit is safe I think
async def get_all_restriction_names_for_guild(guild_id: int):
    restrictions = await database.fetch_all(query="SELECT restriction_name FROM guild_restrictions WHERE guild_id = ? LIMIT 25", parameters=(guild_id,))
    return [row[0] for row in restrictions] # extract the name from the tuple, leaving this comment here so I know why i do it like this.

async def generate_appeal_embed(guild_id: int) -> discord.Embed:
    instructions = await get_appeal_instructions_for_server(guild_id=guild_id)
    if instructions:
        return discord.Embed(
            title=f"Appeal Information",
            description=instructions,
            color=discord.Color.dark_red()
        )
    return None

# todo: Maybe don't fetch all at once? Might be bad when the bot gets big, which it probably won't but yknow
async def fetch_all_pending_timed_bans():
    pending_bans = await database.fetch_all(query="SELECT * FROM timed_bans")
    return [TimedBan(timed_ban_entry_id=pending_ban[0], guild_id=pending_ban[1], user_id=pending_ban[2], unban_unix_timestamp=pending_ban[3]) for pending_ban in pending_bans]

async def delete_timed_ban_entry(timed_ban_entry_id: int):
    await database.execute("DELETE FROM timed_bans WHERE timed_ban_entry_id = ?", parameters=(timed_ban_entry_id,))

async def delete_timed_ban_for_user_id(user_id: int, guild_id: int):
    await database.execute("DELETE FROM timed_bans WHERE user_id = ? AND guild_id = ?", parameters=(user_id, guild_id,))