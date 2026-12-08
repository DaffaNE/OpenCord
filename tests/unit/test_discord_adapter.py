"""Discord adapter tests.

The Discord SDK is never connected. Raw messages are simulated with locally
created objects, following pytest's fixture and monkeypatch guidance.
"""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from opencord import client
from opencord.models.activity import (
    ActivityState,
    PermissionChoice,
    PermissionPrompt,
)
from opencord.client.discord_adapter import DiscordAdapter
from opencord.common.exceptions import DiscordAdapterError
from tests.constants.mock_constants import (
    MOCK_BOT_ID,
    MOCK_CHANNEL_ID,
    MOCK_PROMPT,
    MOCK_USER_ID,
)

pytestmark = [pytest.mark.unit, pytest.mark.adapter]


class FakeClient:
    """Minimal discord.Client stand-in for lifecycle tests."""

    def __init__(self, intents):
        """Store handlers and a fake bot user."""

        self.intents = intents
        self.user = SimpleNamespace(id=int(MOCK_BOT_ID))
        self.handlers = {}

    def event(self, handler):
        """Register an event coroutine."""

        self.handlers[handler.__name__] = handler

    async def start(self, token):
        """Simulate Discord readiness."""

        await self.handlers["on_ready"]()

    async def close(self):
        """Simulate closing the connection."""

        return None


class TestDiscordAdapter:
    """Behavior of the isolated Discord SDK adapter."""

    @staticmethod
    def _make_raw_message(content=MOCK_PROMPT, bot_author=False):
        """Build a minimal object shaped like a discord.Message."""

        return SimpleNamespace(
            id=100,
            author=SimpleNamespace(id=int(MOCK_USER_ID), bot=bot_author),
            channel=SimpleNamespace(id=int(MOCK_CHANNEL_ID)),
            content=content,
            mentions=[SimpleNamespace(id=int(MOCK_BOT_ID))],
        )

    def test_handle_message_should_create_normalized_message(self, logger):
        """A raw Discord message becomes an SDK-independent Message model."""

        captured = []

        async def on_message(message):
            captured.append(message)

        adapter = DiscordAdapter("token", on_message, logger)
        adapter._client = SimpleNamespace(user=SimpleNamespace(id=int(MOCK_BOT_ID)))

        asyncio.run(
            adapter.on_message(self._make_raw_message(f"ping <@{MOCK_BOT_ID}>"))
        )

        assert len(captured) == 1
        assert captured[0].author_id == MOCK_USER_ID
        assert captured[0].mentions_bot is True
        assert captured[0].clean_content == "ping"

    def test_handle_message_should_ignore_messages_from_other_bots(self, logger):
        """Messages authored by bots never reach the service layer."""

        captured = []

        async def on_message(message):
            captured.append(message)

        adapter = DiscordAdapter("token", on_message, logger)

        asyncio.run(adapter.on_message(self._make_raw_message(bot_author=True)))

        assert captured == []

    def test_handle_message_should_set_thread_id_for_thread_channel(
        self, logger, monkeypatch
    ):
        """Messages in Discord threads carry an explicit thread ID."""

        class FakeThread:
            """Stand-in for discord.Thread."""

            id = 555

        fake_discord = SimpleNamespace(
            Thread=FakeThread,
            DMChannel=type("DMChannel", (), {}),
        )
        monkeypatch.setattr(client.discord_adapter, "discord", fake_discord)
        captured = []

        async def on_message(message):
            captured.append(message)

        adapter = DiscordAdapter("token", on_message, logger)
        adapter._client = SimpleNamespace(user=SimpleNamespace(id=int(MOCK_BOT_ID)))
        raw = self._make_raw_message()
        raw.channel = FakeThread()

        asyncio.run(adapter.on_message(raw))

        assert captured[0].thread_id == "555"
        assert captured[0].session_key == "ch:555"

    def test_on_message_should_read_thread_history(self, logger, monkeypatch):
        """Prior thread messages are captured as conversation context."""

        class FakeThread:
            id = 555

            async def history(self, limit):
                for mid, name, content in (
                    (3, "eous", "current"),
                    (2, "bob", "second"),
                    (1, "alice", "first"),
                ):
                    yield SimpleNamespace(
                        id=mid,
                        author=SimpleNamespace(id=mid, name=name),
                        content=content,
                    )

        fake_discord = SimpleNamespace(
            Thread=FakeThread,
            DMChannel=type("DMChannel", (), {}),
        )
        monkeypatch.setattr(client.discord_adapter, "discord", fake_discord)
        captured = []

        async def on_message(message):
            captured.append(message)

        adapter = DiscordAdapter("token", on_message, logger)
        adapter._client = SimpleNamespace(user=SimpleNamespace(id=int(MOCK_BOT_ID)))
        raw = self._make_raw_message()
        raw.id = 3
        raw.channel = FakeThread()

        asyncio.run(adapter.on_message(raw))

        assert captured[0].history == ("alice: first", "bob: second")

    def test_handle_message_should_contain_handler_errors(self, logger):
        """A failing service callback is logged, not propagated to Discord."""

        async def on_message(message):
            raise RuntimeError("handler failed")

        adapter = DiscordAdapter("token", on_message, logger)
        adapter._client = SimpleNamespace(user=SimpleNamespace(id=int(MOCK_BOT_ID)))

        asyncio.run(adapter.on_message(self._make_raw_message()))

    def test_send_message_should_send_content_to_channel(self, logger):
        """Outbound text is passed to the resolved Discord channel."""

        adapter = DiscordAdapter("token", AsyncMock(), logger)
        send = AsyncMock()
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=SimpleNamespace(send=send))
        )

        asyncio.run(adapter.send_message(MOCK_CHANNEL_ID, MOCK_PROMPT))

        send.assert_awaited_once_with(MOCK_PROMPT)

    def test_send_message_should_raise_when_adapter_not_started(self, logger):
        """Sending before connection raises a Discord adapter error."""

        adapter = DiscordAdapter("token", AsyncMock(), logger)

        with pytest.raises(DiscordAdapterError):
            asyncio.run(adapter.send_message(MOCK_CHANNEL_ID, MOCK_PROMPT))

    def test_send_message_should_wrap_channel_failures(self, logger):
        """Fetch failures become adapter errors instead of raw SDK errors."""

        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(side_effect=RuntimeError("channel gone"))
        )

        with pytest.raises(DiscordAdapterError):
            asyncio.run(adapter.send_message(MOCK_CHANNEL_ID, MOCK_PROMPT))

    def test_add_reaction_should_react_to_message(self, logger):
        """Reactions are forwarded to the resolved Discord message."""

        add_reaction = AsyncMock()
        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(
                return_value=SimpleNamespace(
                    fetch_message=AsyncMock(
                        return_value=SimpleNamespace(add_reaction=add_reaction)
                    )
                )
            )
        )

        asyncio.run(adapter.add_reaction(MOCK_CHANNEL_ID, "100", "👀"))

        add_reaction.assert_awaited_once_with("👀")

    def test_add_reaction_should_be_safe_without_client(self, logger):
        """Reactions are ignored when the adapter is disconnected."""

        adapter = DiscordAdapter("token", AsyncMock(), logger)

        asyncio.run(adapter.add_reaction(MOCK_CHANNEL_ID, "100", "👀"))

    def test_remove_reaction_should_use_bot_user(self, logger):
        """Removing a reaction passes the bot user to Discord."""

        remove = AsyncMock()
        bot_user = SimpleNamespace(id=int(MOCK_BOT_ID))
        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            user=bot_user,
            fetch_channel=AsyncMock(
                return_value=SimpleNamespace(
                    fetch_message=AsyncMock(
                        return_value=SimpleNamespace(remove_reaction=remove)
                    )
                )
            ),
        )

        asyncio.run(adapter.remove_reaction(MOCK_CHANNEL_ID, "100", "👀"))

        remove.assert_awaited_once_with("👀", bot_user)

    def test_create_thread_should_return_new_thread_id(self, logger):
        """Thread creation fetches the message and returns its new ID."""

        create_thread = AsyncMock(return_value=SimpleNamespace(id=555))
        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(
                return_value=SimpleNamespace(
                    fetch_message=AsyncMock(
                        return_value=SimpleNamespace(create_thread=create_thread)
                    )
                )
            )
        )

        result = asyncio.run(
            adapter.create_thread(MOCK_CHANNEL_ID, "100", "hello")
        )

        assert result == "555"
        create_thread.assert_awaited_once_with(name="hello")

    def test_activity_card_should_use_labeled_emoji_fields(self, logger):
        """Card fields carry the inquiry label and field emojis."""

        captured = {}

        async def send(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(id=123)

        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=SimpleNamespace(send=send))
        )
        state = ActivityState(
            key="ch:1",
            prompt="test prompt",
            status="running",
            model="model",
            effort="medium",
            elapsed_seconds=0,
        )

        asyncio.run(adapter.create_activity_card(MOCK_CHANNEL_ID, state))

        embed = captured["embed"]
        assert "Inquiry : " in embed.description
        assert "test prompt" in embed.description
        names = [field.name for field in embed.fields]
        assert "🤖 Model" in names
        assert "⚡ Effort" in names
        assert "⏱️ Elapsed" in names
        assert "📋 Latest logs" in names
        assert embed.footer.text == "🌿 - · 🤖 model"

    def test_activity_card_should_render_branch_in_footer(self, logger):
        """The footer shows the branch and model together."""

        captured = {}

        async def send(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(id=123)

        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=SimpleNamespace(send=send))
        )
        state = ActivityState(
            key="ch:1",
            prompt="test",
            status="running",
            model="model",
            effort="medium",
            elapsed_seconds=0,
            branch="feature/demo",
        )

        asyncio.run(adapter.create_activity_card(MOCK_CHANNEL_ID, state))

        assert captured["embed"].footer.text == "🌿 feature/demo · 🤖 model"

    def test_edit_activity_card_should_repost_when_edit_fails(self, logger):
        """A failed card edit falls back to a plain text message."""

        sent = []

        async def send(content):
            sent.append(content)
            return SimpleNamespace(id=999)

        async def broken_edit(**kwargs):
            raise RuntimeError("edit failed")

        channel = SimpleNamespace(
            fetch_message=AsyncMock(
                return_value=SimpleNamespace(edit=broken_edit)
            ),
            send=send,
        )
        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=channel)
        )
        state = ActivityState(
            key="ch:1",
            prompt="test",
            status="done",
            model="model",
            effort="medium",
            elapsed_seconds=4,
            branch="main",
        )

        asyncio.run(adapter.edit_activity_card(MOCK_CHANNEL_ID, "123", state))

        assert len(sent) == 1
        assert "Activity Complete" in sent[0]
        assert "Branch : main" in sent[0]

    def test_activity_card_should_include_cancel_button(self, logger):
        """A running card carries a working cancel button."""

        captured = {}

        async def send(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(id=123)

        async def on_cancel(key):
            captured["cancelled"] = key

        adapter = DiscordAdapter("token", AsyncMock(), logger, on_cancel=on_cancel)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=SimpleNamespace(send=send))
        )
        state = ActivityState(
            key="ch:1",
            prompt="test",
            status="running",
            model="model",
            effort="medium",
            elapsed_seconds=0,
        )

        asyncio.run(adapter.create_activity_card(MOCK_CHANNEL_ID, state))

        view = captured["view"]
        assert view is not None
        assert len(view.children) == 1
        assert view.children[0].label == "Cancel"
        assert view.children[0].custom_id == "cancel:ch:1"

    def test_activity_card_should_offer_permission_choices(self, logger):
        """Pending permission requests add option and wait buttons."""

        captured = {}

        async def send(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(id=123)

        async def on_cancel(key):
            pass

        async def on_permission(key, request_id, decision):
            pass

        async def on_wait(key):
            pass

        adapter = DiscordAdapter(
            "token", AsyncMock(), logger,
            on_cancel=on_cancel,
            on_permission=on_permission,
            on_wait=on_wait,
        )
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=SimpleNamespace(send=send))
        )
        state = ActivityState(
            key="ch:1",
            prompt="test",
            status="running",
            model="model",
            effort="medium",
            elapsed_seconds=0,
            permission=PermissionPrompt(
                request_id="perm_1",
                action="bash",
                resources=("pytest -q",),
                message="",
                choices=(
                    PermissionChoice("once", "Allow once", "Approve once."),
                    PermissionChoice("always", "Always allow", "Approve always."),
                    PermissionChoice("reject", "Reject", "Deny."),
                ),
            ),
        )

        asyncio.run(adapter.create_activity_card(MOCK_CHANNEL_ID, state))

        labels = [child.label for child in captured["view"].children]
        assert "Allow once" in labels
        assert "Always allow" in labels
        assert "Reject" in labels
        assert "Write it myself" in labels
        assert "Cancel" in labels

    def test_typing_should_yield_without_client(self, logger):
        """The typing context is a safe no-op when disconnected."""

        adapter = DiscordAdapter("token", AsyncMock(), logger)

        async def scenario():
            async with adapter.typing(MOCK_CHANNEL_ID):
                return True

        assert asyncio.run(scenario()) is True

    def test_typing_should_use_channel_typing_when_connected(self, logger):
        """A connected adapter forwards the typing indicator to Discord."""

        entered = []

        @asynccontextmanager
        async def typing():
            entered.append(True)
            yield

        adapter = DiscordAdapter("token", AsyncMock(), logger)
        adapter._client = SimpleNamespace(
            fetch_channel=AsyncMock(return_value=SimpleNamespace(typing=typing))
        )

        async def scenario():
            async with adapter.typing(MOCK_CHANNEL_ID):
                return len(entered)

        assert asyncio.run(scenario()) == 1

    def test_start_and_stop_should_manage_fake_client(self, logger, monkeypatch):
        """Adapter lifecycle starts and stops the wrapped Discord client."""

        fake_discord = SimpleNamespace(
            Client=FakeClient,
            Intents=SimpleNamespace(default=lambda: SimpleNamespace()),
        )
        monkeypatch.setattr(client.discord_adapter, "discord", fake_discord)
        adapter = DiscordAdapter("token", AsyncMock(), logger)

        async def scenario():
            await adapter.start()
            assert adapter.bot_id == MOCK_BOT_ID
            await adapter.stop()

        asyncio.run(scenario())

    def test_start_should_build_command_tree_with_registrar(
        self, logger, monkeypatch
    ):
        """A registrar builds one tree and receives it before connecting."""

        class FakeTree:
            """Stand-in for the command tree wrapper."""

            def __init__(self, client=None, tree=None):
                self.client = client
                self.deployed = []

            async def deploy(self, guild_id=None):
                self.deployed.append(guild_id)
                return 4

            async def undeploy(self, guild_id=None):
                return 2

        fake_discord = SimpleNamespace(
            Client=FakeClient,
            Intents=SimpleNamespace(default=lambda: SimpleNamespace()),
        )
        monkeypatch.setattr(client.discord_adapter, "discord", fake_discord)
        monkeypatch.setattr(client.discord_adapter, "CommandTree", FakeTree)
        registered = []
        adapter = DiscordAdapter(
            "token",
            AsyncMock(),
            logger,
            command_registrar=lambda tree: registered.append(tree) or 1,
        )

        async def scenario():
            await adapter.start()
            assert adapter.commands is registered[0]
            assert await adapter.deploy_commands("123456789012345678") == 4
            assert await adapter.undeploy_commands() == 2
            await adapter.stop()

        asyncio.run(scenario())

        assert len(registered) == 1
        assert registered[0].client is adapter._client

    def test_start_should_skip_commands_without_registrar(self, logger, monkeypatch):
        """Without a registrar the adapter holds no command tree."""

        fake_discord = SimpleNamespace(
            Client=FakeClient,
            Intents=SimpleNamespace(default=lambda: SimpleNamespace()),
        )
        monkeypatch.setattr(client.discord_adapter, "discord", fake_discord)
        adapter = DiscordAdapter("token", AsyncMock(), logger)

        async def scenario():
            await adapter.start()
            assert adapter.commands is None
            await adapter.stop()

        asyncio.run(scenario())

    def test_deploy_commands_should_raise_without_tree(self, logger):
        """Publishing before a tree exists is a clear adapter error."""

        adapter = DiscordAdapter("token", AsyncMock(), logger)

        with pytest.raises(DiscordAdapterError):
            asyncio.run(adapter.deploy_commands())

        with pytest.raises(DiscordAdapterError):
            asyncio.run(adapter.undeploy_commands())
