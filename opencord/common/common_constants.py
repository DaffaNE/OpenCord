"""Application-wide immutable values."""

APP_NAME = "OpenCord"
APP_VERSION = "1.0.0"

DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_CHUNK_SIZE = 1900
DISCORD_MESSAGE_LIMIT = 2000
DEFAULT_API_RETRY_INTERVAL = 1.0
DEFAULT_LOG_LEVEL = "INFO"
DISCORD_THREAD_NAME_LIMIT = 100
ACTIVITY_REFRESH_SECONDS = 5
ACTIVITY_LOG_LIMIT = 5
THREAD_HISTORY_LIMIT = 10
MENTION_REACTION = "👀"
DONE_REACTION = "✅"
CANCEL_REACTION = "🛑"
DISCORD_CONTEXT_PROMPT = (
    "This message comes from Discord. Use plain Discord text with Discord "
    "Markdown and emoji, in a conversational style. Do not wrap replies in "
    "fenced code blocks and never write a ```text fence; only use backticks "
    "for literal code or commands. Discord has no table or graph formatting, "
    "so show structured data as a simple bulleted list or plain text lines.\n"
    "Discord Markdown rules: *italic* or _italic_; **bold**; ***bold italic***; "
    "__underline__; ~~strikethrough~~; ||spoiler||. Headers use #, ##, ### "
    "with a space after the signs. Subtext uses -# with a space after it. "
    "Lists use -, * or 1. with a space after the marker; indent with two "
    "spaces. Links are [label](url). Inline code uses one backtick; multiline "
    "code uses triple backticks only for real code. Block quotes use > with "
    "a space, or >>> for several lines."
)

STATUS_OK = "ok"
STATUS_ERROR = "error"

SESSION_KEY_DM = "dm"
SESSION_KEY_CHANNEL = "ch"

ERROR_CONFIGURATION = "CONFIGURATION_ERROR"
ERROR_ADAPTER = "ADAPTER_ERROR"
ERROR_EXECUTION = "EXECUTION_ERROR"
ERROR_TIMEOUT = "EXECUTION_TIMEOUT"
ERROR_SERVICE = "SERVICE_ERROR"

NO_REPLY_TEXT = "(No text reply.)"
FALLBACK_REPLY_TEXT = (
    "Ehn-nah? (Both models are taking a nap in the Hollow right now, Phaeton - "
    "please try again in a moment.)"
)
MODEL_UNAVAILABLE_TEXT = (
    "Ehn-nuh? (The model is out of order in the Hollow, Phaeton - "
    "please try again in a moment.)"
)
