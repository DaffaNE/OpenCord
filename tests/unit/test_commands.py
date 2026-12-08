"""Slash command tests.

The Discord SDK command classes are real, but no gateway connection is made.
Callbacks are invoked directly with a small interaction stand-in.
"""

import asyncio
from types import SimpleNamespace

import pytest

from opencord.client.discord_commands import (
    CommandContext,
    CommandTree,
    register_commands,
)
from opencord.common.exceptions import DiscordAdapterError
from opencord.service.access_service import AccessService
from opencord.service.state_store import StateStore

pytestmark = [pytest.mark.unit, pytest.mark.adapter]

USER_A = "111222333444555666"
USER_B = "777888999000111222"


def _run(coroutine):
    """Run one coroutine to completion."""

    return asyncio.run(coroutine)


class FakeAppTree:
    """Stand-in for ``discord.app_commands.CommandTree``."""

    def __init__(self):
        """Start with no commands and empty call logs."""

        self.registered = []
        self.synced = []
        self.copied = []
        self.cleared = []

    def command(self, **kwargs):
        """Record a decorated command and return the function unchanged."""

        def decorator(function):
            self.registered.append(function)
            return function

        return decorator

    def add_command(self, command):
        """Record a command or command group."""

        self.registered.append(command)

    def get_commands(self, *, guild=None):
        """Return the registered commands."""

        return list(self.registered)

    async def sync(self, *, guild=None):
        """Record a sync and return the accepted commands."""

        self.synced.append(guild)
        return list(self.registered)

    def copy_global_to(self, *, guild):
        """Record a global-to-guild copy."""

        self.copied.append(guild)

    def clear_commands(self, *, guild, type=None):
        """Record a clear and drop every registered command."""

        self.cleared.append(guild)
        self.registered.clear()


class FakeResponse:
    """Collect ephemeral replies."""

    def __init__(self):
        """Start with an empty reply list."""

        self.messages = []

    async def send_message(self, text, ephemeral=False):
        """Record one reply."""

        self.messages.append((text, ephemeral))


class FakeInteraction:
    """Minimal interaction with a user ID and a response channel."""

    def __init__(self, user_id):
        """Attach the caller identity and a fresh response recorder."""

        self.user = SimpleNamespace(id=int(user_id))
        self.response = FakeResponse()

    @property
    def text(self):
        """Return the last reply text."""

        return self.response.messages[-1][0]


@pytest.fixture
def store(tmp_path):
    """Return a state store backed by a temporary file."""

    return StateStore(path=tmp_path / "state.json", legacy_sessions_path=None)


@pytest.fixture
def access(store):
    """Return an allowlist service seeded with one user."""

    return AccessService(store=store, fallback=frozenset({USER_A}))


@pytest.fixture
def commands(access):
    """Register the OpenCord commands and return the allow group."""

    client = SimpleNamespace(
        http=SimpleNamespace(),
        _connection=SimpleNamespace(_command_tree=None),
    )
    tree = CommandTree(client=client)
    register_commands(tree, CommandContext(access=access))
    return tree.commands()[0]


def _callback(group, name):
    """Return one command callback from a command group."""

    for command in group.commands:
        if command.name == name:
            return command.callback
    raise AssertionError(f"Missing command: {name}")


class TestCommandTree:
    """Sync, deploy, and undeploy behavior around the SDK tree."""

    def test_requires_a_client_or_tree(self):
        """Building a tree with neither input fails clearly."""

        with pytest.raises(DiscordAdapterError):
            CommandTree()

    def test_sync_should_publish_global_commands(self):
        """Global sync returns how many commands Discord accepted."""

        wrapper = CommandTree(tree=FakeAppTree())
        wrapper.add_command(object())

        assert _run(wrapper.sync()) == 1

    def test_deploy_global_should_not_copy_to_guild(self):
        """A global deploy syncs without a guild copy."""

        fake = FakeAppTree()
        wrapper = CommandTree(tree=fake)
        wrapper.add_command(object())

        assert _run(wrapper.deploy()) == 1
        assert fake.synced == [None]
        assert fake.copied == []

    def test_deploy_to_guild_should_copy_then_sync(self):
        """A guild deploy copies globals and syncs against the guild."""

        fake = FakeAppTree()
        wrapper = CommandTree(tree=fake)
        wrapper.add_command(object())

        assert _run(wrapper.deploy("123456789012345678")) == 1
        assert len(fake.copied) == 1
        assert fake.copied[0].id == 123456789012345678
        assert fake.synced[0].id == 123456789012345678

    def test_deploy_should_reject_invalid_guild(self):
        """A non-numeric guild ID raises an adapter error."""

        wrapper = CommandTree(tree=FakeAppTree())

        with pytest.raises(DiscordAdapterError):
            _run(wrapper.deploy("not-a-guild"))

    def test_undeploy_should_clear_and_report_count(self):
        """Undeploy removes every command and returns the removed count."""

        fake = FakeAppTree()
        wrapper = CommandTree(tree=fake)
        wrapper.add_command(object())
        wrapper.add_command(object())

        assert _run(wrapper.undeploy()) == 2
        assert fake.cleared == [None]
        assert fake.get_commands() == []

    def test_undeploy_guild_should_target_the_guild(self):
        """A guild undeploy clears commands for that guild only."""

        fake = FakeAppTree()
        wrapper = CommandTree(tree=fake)
        wrapper.add_command(object())

        assert _run(wrapper.undeploy("123456789012345678")) == 1
        assert fake.cleared[0].id == 123456789012345678

    def test_commands_should_return_registered_entries(self):
        """Registered commands are listed through the wrapper."""

        fake = FakeAppTree()
        wrapper = CommandTree(tree=fake)
        entry = object()

        wrapper.add_command(entry)

        assert wrapper.tree is fake
        assert wrapper.commands() == [entry]

    def test_command_decorator_should_delegate(self):
        """The decorator helper registers through the wrapped tree."""

        fake = FakeAppTree()
        wrapper = CommandTree(tree=fake)

        @wrapper.command(name="demo")
        def demo():
            return None

        assert fake.registered == [demo]


class TestRegisterCommands:
    """Registration of the built-in command groups."""

    def test_register_commands_should_add_allow_group(self, access):
        """Registration adds one group named ``allow``."""

        fake = FakeAppTree()

        count = register_commands(CommandTree(tree=fake), CommandContext(access=access))

        assert count == 1
        assert len(fake.registered) == 1
        assert fake.registered[0].name == "allow"

    def test_allow_group_should_hold_three_commands(self, commands):
        """The group exposes add, remove, and list."""

        names = [command.name for command in commands.commands]

        assert names == ["add", "remove", "list"]


class TestAllowCommands:
    """Behavior of the ``/allow`` subcommands."""

    def test_add_should_allow_new_user(self, commands, access):
        """Adding a valid user stores it and replies ephemerally."""

        interaction = FakeInteraction(USER_A)

        _run(_callback(commands, "add")(interaction, USER_B))

        assert USER_B in _run(access.allowed_users())
        assert f"<@{USER_B}>" in interaction.text
        assert interaction.response.messages[-1][1] is True

    def test_add_should_report_duplicate(self, commands):
        """Adding a listed user reports that it is already allowed."""

        interaction = FakeInteraction(USER_A)

        _run(_callback(commands, "add")(interaction, USER_A))

        assert "already allowed" in interaction.text

    def test_add_should_report_invalid_id(self, commands):
        """A non-snowflake is refused without a traceback."""

        interaction = FakeInteraction(USER_A)

        _run(_callback(commands, "add")(interaction, "not-an-id"))

        assert "not a Discord user ID" in interaction.text

    def test_add_should_deny_unlisted_caller(self, commands):
        """A user outside the allowlist cannot add anyone."""

        interaction = FakeInteraction(USER_B)

        _run(_callback(commands, "add")(interaction, USER_B))

        assert interaction.text == "You are not allowed to manage the allowlist."

    def test_add_should_deny_when_allowlist_is_empty(self, store):
        """An empty allowlist refuses management commands."""

        client = SimpleNamespace(
            http=SimpleNamespace(),
            _connection=SimpleNamespace(_command_tree=None),
        )
        tree = CommandTree(client=client)
        register_commands(
            tree, CommandContext(access=AccessService(store=store))
        )
        interaction = FakeInteraction(USER_A)

        _run(_callback(tree.commands()[0], "add")(interaction, USER_B))

        assert "allowlist is empty" in interaction.text

    def test_remove_should_withdraw_user(self, commands, access, store):
        """Removing a listed user updates the stored allowlist."""

        _run(store.set_section("allowed_users", [USER_A, USER_B]))
        interaction = FakeInteraction(USER_A)

        _run(_callback(commands, "remove")(interaction, USER_B))

        assert _run(access.allowed_users()) == (USER_A,)
        assert f"Removed <@{USER_B}>" in interaction.text

    def test_remove_should_block_last_user(self, commands, access):
        """The last user cannot be removed through the command."""

        interaction = FakeInteraction(USER_A)

        _run(_callback(commands, "remove")(interaction, USER_A))

        assert "last allowed user" in interaction.text
        assert _run(access.allowed_users()) == (USER_A,)

    def test_list_should_show_every_user(self, commands):
        """The list command mentions each allowed user."""

        interaction = FakeInteraction(USER_A)

        _run(_callback(commands, "list")(interaction))

        assert f"<@{USER_A}>" in interaction.text
        assert "Allowed users (1)" in interaction.text

    def test_list_should_explain_open_access(self, store):
        """An empty allowlist reports that everyone may use the bot."""

        client = SimpleNamespace(
            http=SimpleNamespace(),
            _connection=SimpleNamespace(_command_tree=None),
        )
        tree = CommandTree(client=client)
        register_commands(
            tree, CommandContext(access=AccessService(store=store))
        )
        interaction = FakeInteraction(USER_A)

        _run(_callback(tree.commands()[0], "list")(interaction))

        assert "allowlist is empty" in interaction.text

    def test_list_should_truncate_long_output(self, store):
        """A very long allowlist is cut with a marker."""

        users = [str(100000000000000000 + index) for index in range(120)]
        _run(store.set_section("allowed_users", users))
        client = SimpleNamespace(
            http=SimpleNamespace(),
            _connection=SimpleNamespace(_command_tree=None),
        )
        tree = CommandTree(client=client)
        register_commands(
            tree, CommandContext(access=AccessService(store=store))
        )
        interaction = FakeInteraction(users[0])

        _run(_callback(tree.commands()[0], "list")(interaction))

        assert interaction.text.endswith("...(truncated)")
        assert len(interaction.text) <= 1820
