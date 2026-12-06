"""Reusable mock values for OpenCord tests."""

MOCK_BOT_TOKEN = "test-token-value"
MOCK_BOT_ID = "123456789"
MOCK_CHANNEL_ID = "987654321"
MOCK_THREAD_ID = "555666777"
MOCK_USER_ID = "111222333"
MOCK_SESSION_ID = "ses_test_session"
MOCK_USER_MSG_ID = "msg_test_user"
MOCK_PROMPT = "hello bridge"
MOCK_REPLY = "bridge reply"
LONG_TEXT = "x" * 5000

CONFIG_TEMPLATE = """
application:
  name: OpenCord
  version: 1.0.0
  environment: test
discord:
  bot_token: ${DISCORD_BOT_TOKEN}
  command_prefix: "!"
  enabled: true
  allowed_users: ${DISCORD_ALLOWED_USERS}
opencode:
  executable: opencode
  working_directory: ${OPENCORD_WORKING_DIRECTORY}
  timeout: 30
  session_persistence: true
  api_retry_interval: 0.01
  reasoning_effort: medium
  primary_model:
    provider_id: opencode
    model_id: hy4-flash-free
  fallback_model:
    provider_id: opencode
    model_id: iceman-free
gateway:
  log_level: INFO
  auto_reconnect: true
  log_file: ""
  chunk_size: 1900
"""
