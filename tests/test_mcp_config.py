import json
import tomllib

import pytest

from pds import mcp_config
from pds.agents.agy import agy_mcp_config, write_agy_mcp_config
from pds.agents.agy import launch as launch_agy
from pds.agents.claude import installed_smalltalk_dev_plugin_follows_sis_port
from pds.agents.claude import launch as launch_claude
from pds.agents.codex import codex_command
from pds.agents.codex import launch as launch_codex
from pds.agents.cursor_agent import (
    cursor_agent_command,
    cursor_mcp_config,
    write_cursor_mcp_config,
)
from pds.agents.cursor_agent import (
    launch as launch_cursor_agent,
)
from pds.agents.grok import grok_command, grok_mcp_config, write_grok_mcp_config
from pds.agents.grok import launch as launch_grok
from pds.agents.opencode import launch as launch_opencode
from pds.agents.opencode import opencode_mcp_config, write_opencode_mcp_config
from pds.agents.pi import launch as launch_pi
from pds.agents.pi import pi_command, pi_mcp_config, write_pi_mcp_config
from pds.mcp_config import _jsonc_to_json, agent_workdir


def test_cursor_mcp_config_uses_env_interpolation_for_sis_port():
    servers = cursor_mcp_config()["mcpServers"]

    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "${env:SIS_PORT}"
    assert "smalltalk-validator" in servers


def test_cursor_mcp_config_merges_into_existing_servers_without_dropping_them():
    existing = {
        "mcpServers": {
            "playwright": {"command": "npx", "args": ["-y", "@playwright/mcp"]},
            "smalltalk-interop": {"command": "other", "env": {"SIS_PORT": "9999"}},
        },
        "keepThisTopLevel": True,
    }

    merged = cursor_mcp_config(existing=existing)

    assert merged["keepThisTopLevel"] is True
    assert merged["mcpServers"]["playwright"] == existing["mcpServers"]["playwright"]
    assert merged["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${env:SIS_PORT}"
    assert "smalltalk-validator" in merged["mcpServers"]


def test_write_cursor_mcp_config_preserves_existing_project_servers_and_warns(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    path = workdir / ".cursor" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"mcpServers": {"my-server": {"command": "true"}}}) + "\n")

    write_cursor_mcp_config(workdir)

    servers = json.loads(path.read_text())["mcpServers"]
    assert servers["my-server"] == {"command": "true"}
    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "${env:SIS_PORT}"
    assert "Cursor does not support" in capsys.readouterr().err


def test_write_cursor_mcp_config_does_not_warn_when_unchanged(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    write_cursor_mcp_config(workdir)
    capsys.readouterr()

    write_cursor_mcp_config(workdir)

    assert capsys.readouterr().err == ""


def test_cursor_agent_command_omits_approve_mcps_by_default(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()

    command = cursor_agent_command(workdir, ["-p", "/st-eval Smalltalk version"])

    assert command == [
        "cursor-agent",
        "--workspace",
        str(workdir),
        "-p",
        "/st-eval Smalltalk version",
    ]


def test_cursor_agent_command_can_opt_in_to_approve_mcps(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()

    command = cursor_agent_command(workdir, ["-p", "hi"], approve_mcps=True)

    assert command == ["cursor-agent", "--workspace", str(workdir), "--approve-mcps", "-p", "hi"]


def test_opencode_mcp_config_uses_env_interpolation_for_sis_port():
    servers = opencode_mcp_config()["mcp"]

    assert servers["smalltalk-interop"]["environment"]["SIS_PORT"] == "{env:SIS_PORT}"
    assert "smalltalk-validator" in servers


def test_opencode_mcp_config_merges_into_existing_servers_without_dropping_them():
    existing = {
        "mcp": {
            "playwright": {"type": "local", "command": ["npx", "-y", "@playwright/mcp"]},
            "smalltalk-interop": {"type": "local", "command": ["other"], "environment": {"SIS_PORT": "9999"}},
        },
        "keepThisTopLevel": True,
    }

    merged = opencode_mcp_config(existing=existing)

    assert merged["keepThisTopLevel"] is True
    assert merged["mcp"]["playwright"] == existing["mcp"]["playwright"]
    assert merged["mcp"]["smalltalk-interop"]["environment"]["SIS_PORT"] == "{env:SIS_PORT}"
    assert "smalltalk-validator" in merged["mcp"]


def test_write_opencode_mcp_config_preserves_existing_project_servers_and_warns(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    path = workdir / "opencode.json"
    path.write_text(json.dumps({"mcp": {"my-server": {"type": "local", "command": ["true"]}}}) + "\n")

    write_opencode_mcp_config(workdir)

    servers = json.loads(path.read_text())["mcp"]
    assert servers["my-server"] == {"type": "local", "command": ["true"]}
    assert servers["smalltalk-interop"]["environment"]["SIS_PORT"] == "{env:SIS_PORT}"
    assert "merged smalltalk MCP servers" in capsys.readouterr().err


def test_write_opencode_mcp_config_does_not_warn_when_unchanged(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    write_opencode_mcp_config(workdir)
    capsys.readouterr()

    write_opencode_mcp_config(workdir)

    assert capsys.readouterr().err == ""


def test_write_opencode_mcp_config_parses_jsonc_with_comments_and_trailing_commas(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    path = workdir / "opencode.json"
    path.write_text(
        "{\n"
        '  "$schema": "https://opencode.ai/config.json", // keep URLs intact\n'
        '  "mcp": {\n'
        '    "playwright": {"type": "local", "command": ["npx", "-y", "@playwright/mcp"]}, // trailing ok\n'
        "  },\n"
        "}\n"
    )

    write_opencode_mcp_config(workdir)

    servers = json.loads(path.read_text())["mcp"]
    assert servers["smalltalk-interop"]["environment"]["SIS_PORT"] == "{env:SIS_PORT}"
    assert servers["playwright"]["command"] == ["npx", "-y", "@playwright/mcp"]


def test_write_opencode_mcp_config_refuses_symlinked_config(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    target = tmp_path / "outside.json"
    target.write_text("{}")
    (workdir / "opencode.json").symlink_to(target)

    with pytest.raises(FileExistsError, match="symlink"):
        write_opencode_mcp_config(workdir)

    assert target.read_text() == "{}"


def test_write_cursor_mcp_config_refuses_symlinked_directory_leading_outside(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "mcp.json").write_text("{}")
    (workdir / ".cursor").symlink_to(outside)

    with pytest.raises(FileExistsError, match="symlink"):
        write_cursor_mcp_config(workdir)

    assert (outside / "mcp.json").read_text() == "{}"


def test_write_opencode_mcp_config_follows_symlink_inside_workdir(tmp_path):
    workdir = tmp_path / "Stick"
    (workdir / "config").mkdir(parents=True)
    target = workdir / "config" / "opencode.json"
    target.write_text("{}")
    (workdir / "opencode.json").symlink_to(target)

    write_opencode_mcp_config(workdir)

    assert "smalltalk-interop" in json.loads(target.read_text())["mcp"]


def test_agy_mcp_config_sets_sis_port():
    servers = agy_mcp_config(sis_port=8088)["mcpServers"]

    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "8088"
    assert "smalltalk-validator" in servers


def test_agy_mcp_config_without_sis_port_omits_sis_port_env():
    servers = agy_mcp_config()["mcpServers"]

    assert "env" not in servers["smalltalk-interop"]
    assert "smalltalk-validator" in servers


def test_agy_mcp_config_merges_into_existing_servers_without_dropping_them():
    existing = {
        "mcpServers": {
            "playwright": {"command": "npx", "args": ["-y", "@playwright/mcp"]},
            "smalltalk-interop": {"command": "other", "env": {"SIS_PORT": "9999"}},
        },
        "keepThisTopLevel": True,
    }

    merged = agy_mcp_config(existing=existing, sis_port=8088)

    assert merged["keepThisTopLevel"] is True
    assert merged["mcpServers"]["playwright"] == existing["mcpServers"]["playwright"]
    assert merged["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "8088"
    assert "smalltalk-validator" in merged["mcpServers"]


def test_write_agy_mcp_config_preserves_existing_project_servers_and_warns(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    path = workdir / ".agents" / "mcp_config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"mcpServers": {"my-server": {"command": "true"}}}) + "\n")

    write_agy_mcp_config(workdir, sis_port=8088)

    servers = json.loads(path.read_text())["mcpServers"]
    assert servers["my-server"] == {"command": "true"}
    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "8088"
    assert "merged smalltalk MCP servers" in capsys.readouterr().err


def test_write_agy_mcp_config_does_not_warn_when_unchanged(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    write_agy_mcp_config(workdir, sis_port=8088)
    capsys.readouterr()

    write_agy_mcp_config(workdir, sis_port=8088)

    assert capsys.readouterr().err == ""


def test_write_agy_mcp_config_follows_symlink_inside_workdir(tmp_path):
    workdir = tmp_path / "Stick"
    (workdir / "config").mkdir(parents=True)
    target = workdir / "config" / "mcp_config.json"
    target.write_text("{}")
    (workdir / ".agents").mkdir(parents=True)
    (workdir / ".agents" / "mcp_config.json").symlink_to(target)

    write_agy_mcp_config(workdir, sis_port=8088)

    assert "smalltalk-interop" in json.loads(target.read_text())["mcpServers"]


@pytest.mark.parametrize(
    ("jsonc", "expected"),
    [
        ('{"a": 1 /* block */, "b": 2}', {"a": 1, "b": 2}),
        ('{"a": /* multi\nline */ 1}', {"a": 1}),
        ('{"url": "https://example.com/*not-a-comment*/"}', {"url": "https://example.com/*not-a-comment*/"}),
        ('{"q": "say \\"hi\\" // not a comment"}', {"q": 'say "hi" // not a comment'}),
        ('{"a": 1// comment\n}', {"a": 1}),
        ('{"a": [1, 2, /* c */ ], }', {"a": [1, 2]}),
        ('{"a": "x,}"}', {"a": "x,}"}),
    ],
)
def test_jsonc_to_json_strips_comments_and_trailing_commas_only_outside_strings(jsonc, expected):
    assert json.loads(_jsonc_to_json(jsonc)) == expected


def test_jsonc_to_json_drops_unterminated_block_comment_to_end_of_text():
    assert _jsonc_to_json('{"a": 1} /* never closed') == '{"a": 1} '


def test_pi_mcp_config_uses_env_interpolation_for_sis_port():
    servers = pi_mcp_config()["mcpServers"]

    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert "smalltalk-validator" in servers


def test_pi_mcp_config_merges_into_existing_servers_without_dropping_them():
    existing = {
        "mcpServers": {
            "filesystem": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]},
            "smalltalk-interop": {"command": "other", "env": {"SIS_PORT": "9999"}},
        },
        "keepThisTopLevel": True,
    }

    merged = pi_mcp_config(existing=existing)

    assert merged["keepThisTopLevel"] is True
    assert merged["mcpServers"]["filesystem"] == existing["mcpServers"]["filesystem"]
    assert merged["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert "smalltalk-validator" in merged["mcpServers"]


def test_write_pi_mcp_config_preserves_existing_project_servers_and_warns(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    path = workdir / ".pi" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"mcpServers": {"my-server": {"command": "true"}}}) + "\n")

    write_pi_mcp_config(workdir)

    servers = json.loads(path.read_text())["mcpServers"]
    assert servers["my-server"] == {"command": "true"}
    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    warning = capsys.readouterr().err
    assert "SIS_PORT=${SIS_PORT}" in warning
    assert "smalltalk servers will not start" in warning
    assert "8086" not in warning


def test_write_pi_mcp_config_does_not_warn_when_unchanged(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    write_pi_mcp_config(workdir)
    capsys.readouterr()

    write_pi_mcp_config(workdir)

    assert capsys.readouterr().err == ""


def test_write_pi_mcp_config_parses_jsonc_with_comments_and_trailing_commas(tmp_path):
    workdir = tmp_path / "Stick"
    path = workdir / ".pi" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        "{\n"
        '  "$schema": "https://pi.dev/schemas/mcp.schema.json", // keep URLs intact\n'
        '  "mcpServers": {\n'
        '    "filesystem": { "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."], },\n'
        "  },\n"
        "}\n"
    )

    write_pi_mcp_config(workdir)

    config = json.loads(path.read_text())
    assert config["$schema"] == "https://pi.dev/schemas/mcp.schema.json"
    assert config["mcpServers"]["filesystem"]["command"] == "npx"
    assert config["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"


def test_write_pi_mcp_config_refuses_symlinked_directory_leading_outside(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "mcp.json").write_text("{}")
    (workdir / ".pi").symlink_to(outside)

    with pytest.raises(FileExistsError, match="symlink"):
        write_pi_mcp_config(workdir)

    assert (outside / "mcp.json").read_text() == "{}"


def test_pi_command_trusts_the_project_unless_the_user_already_chose():
    assert pi_command(["-p", "fix tests"]) == ["pi", "--approve", "-p", "fix tests"]
    assert pi_command(["--no-approve", "-p", "fix tests"]) == ["pi", "--no-approve", "-p", "fix tests"]
    assert pi_command(["-na"]) == ["pi", "-na"]
    assert pi_command(["--approve"]) == ["pi", "--approve"]
    assert pi_command(["-p", "explain --approve"]) == ["pi", "--approve", "-p", "explain --approve"]
    assert pi_command(["--", "-a", "the prompt"]) == ["pi", "--approve", "--", "-a", "the prompt"]
    assert pi_command(["-p", "fix tests", "--no-approve"]) == ["pi", "-p", "fix tests", "--no-approve"]


def test_launch_pi_defaults_workdir_to_cwd(layout, monkeypatch, capsys, tmp_path):
    executed = []
    changed_dirs = []
    workdir = tmp_path / "cwd-project"
    workdir.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(workdir))

    launch_pi(layout, 1, ["-p", "/st-eval Smalltalk version"])

    err = capsys.readouterr().err
    assert "pds slot 1 up" in err
    assert "merged smalltalk MCP servers" in err
    assert json.loads((workdir / ".pi" / "mcp.json").read_text()) == pi_mcp_config()
    assert mcp_config.os.environ["SIS_PORT"] == "8087"
    assert changed_dirs == [workdir.resolve()]
    assert executed[0] == ["pi", "--approve", "-p", "/st-eval Smalltalk version"]


def test_launch_pi_with_workdir_keeps_env_interpolation_for_each_slot(layout, monkeypatch, capsys, tmp_path):
    executed = []
    changed_dirs = []
    stick = tmp_path / "Stick"
    stick.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)

    launch_pi(layout, 1, ["-p", "fix tests"], workdir=stick)
    assert mcp_config.os.environ["SIS_PORT"] == "8087"

    launch_pi(layout, 3, ["--no-approve", "-p", "fix tests"], workdir=stick)

    config = json.loads((stick / ".pi" / "mcp.json").read_text())
    assert config["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert mcp_config.os.environ["SIS_PORT"] == "8089"
    assert changed_dirs == [stick.resolve(), stick.resolve()]
    assert executed[-1] == ["pi", "--no-approve", "-p", "fix tests"]


def test_launch_opencode_defaults_workdir_to_cwd(layout, monkeypatch, capsys, tmp_path):
    executed = []
    changed_dirs = []
    workdir = tmp_path / "cwd-project"
    workdir.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(workdir))

    launch_opencode(layout, 2, ["run", "/st-eval Smalltalk version"])

    err = capsys.readouterr().err
    assert "pds slot 2 up" in err
    assert "merged smalltalk MCP servers" in err
    assert json.loads((workdir / "opencode.json").read_text()) == opencode_mcp_config()
    assert mcp_config.os.environ["SIS_PORT"] == "8088"
    assert changed_dirs == [workdir.resolve()]
    assert executed[0] == ["opencode", "run", "/st-eval Smalltalk version"]


def test_launch_opencode_with_workdir_sets_sis_port_for_each_slot(layout, monkeypatch, capsys, tmp_path):
    executed = []
    changed_dirs = []
    stick = tmp_path / "Stick"
    stick.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)

    launch_opencode(layout, 1, ["run", "fix tests"], workdir=stick)
    assert mcp_config.os.environ["SIS_PORT"] == "8087"

    launch_opencode(layout, 3, ["run", "fix tests"], workdir=stick)

    config = json.loads((stick / "opencode.json").read_text())
    assert config["mcp"]["smalltalk-interop"]["environment"]["SIS_PORT"] == "{env:SIS_PORT}"
    assert mcp_config.os.environ["SIS_PORT"] == "8089"
    assert changed_dirs == [stick.resolve(), stick.resolve()]
    assert executed[-1] == ["opencode", "run", "fix tests"]


def test_launch_agy_defaults_workdir_to_cwd(layout, monkeypatch, capsys, tmp_path):
    executed = []
    changed_dirs = []
    workdir = tmp_path / "cwd-project"
    workdir.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(workdir))

    launch_agy(layout, 2, ["-p", "/st-eval Smalltalk version"])

    err = capsys.readouterr().err
    assert "pds slot 2 up" in err
    assert "merged smalltalk MCP servers" in err
    assert json.loads((workdir / ".agents" / "mcp_config.json").read_text()) == agy_mcp_config(sis_port=8088)
    assert mcp_config.os.environ["SIS_PORT"] == "8088"
    assert changed_dirs == [workdir.resolve()]
    assert executed[0] == ["agy", "-p", "/st-eval Smalltalk version"]


def test_launch_agy_with_workdir_sets_sis_port_for_each_slot(layout, monkeypatch, capsys, tmp_path):
    executed = []
    changed_dirs = []
    stick = tmp_path / "Stick"
    stick.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)

    launch_agy(layout, 1, ["-p", "fix tests"], workdir=stick)
    assert mcp_config.os.environ["SIS_PORT"] == "8087"
    config1 = json.loads((stick / ".agents" / "mcp_config.json").read_text())
    assert config1["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "8087"

    launch_agy(layout, 3, ["-p", "fix tests"], workdir=stick)
    assert mcp_config.os.environ["SIS_PORT"] == "8089"
    config3 = json.loads((stick / ".agents" / "mcp_config.json").read_text())
    assert config3["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "8089"

    assert changed_dirs == [stick.resolve(), stick.resolve()]
    assert executed[-1] == ["agy", "-p", "fix tests"]


def test_codex_command_sets_workdir_and_slot_mcp_config(tmp_path):
    command = codex_command(tmp_path, 8087, ["-p", "fix tests"])

    assert command == [
        "codex",
        "--cd",
        str(tmp_path),
        "--config",
        'mcp_servers.smalltalk-interop.command="uvx"',
        "--config",
        'mcp_servers.smalltalk-interop.args=["--from", "git+https://github.com/mumez/smalltalk-interop-mcp-server.git", "smalltalk-interop-mcp-server"]',
        "--config",
        'mcp_servers.smalltalk-interop.env.SIS_PORT="8087"',
        "--config",
        'mcp_servers.smalltalk-validator.command="uvx"',
        "--config",
        'mcp_servers.smalltalk-validator.args=["--from", "git+https://github.com/mumez/smalltalk-validator-mcp-server.git@main", "smalltalk-validator-mcp-server"]',
        "-p",
        "fix tests",
    ]


def test_launch_codex_uses_slot_mcp_config_and_sis_port(layout, monkeypatch, capsys, tmp_path):
    executed = []
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(tmp_path))
    monkeypatch.delenv("SIS_PORT", raising=False)

    launch_codex(layout, 2, ["-p", "fix tests"])

    assert "pds slot 2 up" in capsys.readouterr().err
    assert executed[0][0:3] == ["codex", "--cd", str(tmp_path)]
    assert executed[0][-2:] == ["-p", "fix tests"]
    assert mcp_config.os.environ["SIS_PORT"] == "8088"


def test_agent_workdir_defaults_to_cwd(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(tmp_path))

    assert agent_workdir() == tmp_path.resolve()


def test_agent_workdir_rejects_missing_directory(tmp_path):
    with pytest.raises(FileNotFoundError, match="workdir does not exist"):
        agent_workdir(tmp_path / "missing")


def install_smalltalk_dev_plugin(claude_config_dir, mcp_json_text):
    install_path = claude_config_dir / "plugins" / "cache" / "smalltalk-dev"
    install_path.mkdir(parents=True)
    (install_path / ".mcp.json").write_text(mcp_json_text)
    (claude_config_dir / "plugins" / "installed_plugins.json").write_text(
        json.dumps({"plugins": {"smalltalk-dev@smalltalk-dev-marketplace": [{"installPath": str(install_path)}]}})
    )


@pytest.fixture
def claude_config_dir(monkeypatch, tmp_path):
    config_dir = tmp_path / "claude-config"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
    return config_dir


def test_installed_smalltalk_dev_plugin_follows_sis_port(claude_config_dir):
    install_smalltalk_dev_plugin(claude_config_dir, '{"env": {"SIS_PORT": "${SIS_PORT:-8086}"}}')

    assert installed_smalltalk_dev_plugin_follows_sis_port()


def test_installed_smalltalk_dev_plugin_with_fixed_port_does_not_follow_sis_port(claude_config_dir):
    install_smalltalk_dev_plugin(claude_config_dir, '{"env": {"SIS_PORT": "8086"}}')

    assert not installed_smalltalk_dev_plugin_follows_sis_port()


def test_missing_smalltalk_dev_plugin_does_not_follow_sis_port(claude_config_dir):
    assert not installed_smalltalk_dev_plugin_follows_sis_port()


@pytest.mark.parametrize(
    "installed_plugins_text",
    [
        "{not json",
        json.dumps({"plugins": {"smalltalk-dev@smalltalk-dev-marketplace": [{"path": "renamed-key"}]}}),
        json.dumps({"plugins": {"smalltalk-dev@smalltalk-dev-marketplace": ["not-a-dict"]}}),
        json.dumps({"plugins": ["not-a-dict"]}),
        json.dumps({"plugins": {"smalltalk-dev@smalltalk-dev-marketplace": [{"installPath": "/missing"}]}}),
    ],
)
def test_unexpected_installed_plugins_file_does_not_follow_sis_port(claude_config_dir, installed_plugins_text):
    (claude_config_dir / "plugins").mkdir(parents=True)
    (claude_config_dir / "plugins" / "installed_plugins.json").write_text(installed_plugins_text)

    assert not installed_smalltalk_dev_plugin_follows_sis_port()


def test_launch_claude_still_runs_when_installed_plugins_file_is_malformed(
    layout, monkeypatch, capsys, claude_config_dir
):
    executed = []
    (claude_config_dir / "plugins").mkdir(parents=True)
    (claude_config_dir / "plugins" / "installed_plugins.json").write_text("{not json")
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", lambda path: None)

    launch_claude(layout, 1, [])

    assert executed == [["claude"]]
    assert "smalltalk-dev plugin does not read SIS_PORT" in capsys.readouterr().err


def test_launch_claude_warns_when_slot_is_not_running(layout, monkeypatch, capsys, claude_config_dir):
    install_smalltalk_dev_plugin(claude_config_dir, '{"env": {"SIS_PORT": "${SIS_PORT:-8086}"}}')
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: None)
    monkeypatch.setattr(mcp_config.os, "chdir", lambda path: None)

    launch_claude(layout, 1, [])

    err = capsys.readouterr().err
    assert "pds slot 1 up" in err
    assert "smalltalk-dev plugin" not in err


def test_launch_claude_warns_when_plugin_has_fixed_port(layout, monkeypatch, capsys, claude_config_dir):
    install_smalltalk_dev_plugin(claude_config_dir, '{"env": {"SIS_PORT": "8086"}}')
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: None)
    monkeypatch.setattr(mcp_config.os, "chdir", lambda path: None)

    launch_claude(layout, 1, [])

    assert "smalltalk-dev plugin does not read SIS_PORT" in capsys.readouterr().err


def test_launch_claude_defaults_workdir_to_cwd(layout, monkeypatch, tmp_path, claude_config_dir):
    changed_dirs = []
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: None)
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(tmp_path))

    launch_claude(layout, 1, [])

    assert changed_dirs == [tmp_path.resolve()]


def test_launch_claude_runs_plain_claude_in_workdir_with_slot_sis_port(
    layout, monkeypatch, tmp_path, claude_config_dir
):
    executed = []
    changed_dirs = []
    stick = tmp_path / "Stick"
    stick.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", changed_dirs.append)

    launch_claude(layout, 2, ["-p", "fix Stick"], workdir=stick)

    assert changed_dirs == [stick.resolve()]
    assert executed == [["claude", "-p", "fix Stick"]]
    assert mcp_config.os.environ["SIS_PORT"] == "8088"
    assert not (layout.slots_dir / "slot2" / "mcp.json").exists()


def test_launch_cursor_agent_defaults_workdir_to_cwd(layout, monkeypatch, capsys, tmp_path):
    executed = []
    workdir = tmp_path / "cwd-project"
    workdir.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(workdir))

    launch_cursor_agent(layout, 2, ["-p", "/st-eval Smalltalk version"])

    err = capsys.readouterr().err
    assert "pds slot 2 up" in err
    assert "Cursor does not support" in err
    assert json.loads((workdir / ".cursor" / "mcp.json").read_text()) == cursor_mcp_config()
    assert mcp_config.os.environ["SIS_PORT"] == "8088"
    assert executed[0] == [
        "cursor-agent",
        "--workspace",
        str(workdir.resolve()),
        "-p",
        "/st-eval Smalltalk version",
    ]


def test_launch_cursor_agent_with_workdir_sets_sis_port_for_each_slot(layout, monkeypatch, capsys, tmp_path):
    executed = []
    stick = tmp_path / "Stick"
    stick.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))

    launch_cursor_agent(layout, 1, ["-p", "fix tests"], workdir=stick)
    first_config = (stick / ".cursor" / "mcp.json").read_text()
    assert mcp_config.os.environ["SIS_PORT"] == "8087"

    launch_cursor_agent(layout, 2, ["-p", "fix tests"], workdir=stick, approve_mcps=True)

    assert first_config == (stick / ".cursor" / "mcp.json").read_text()
    assert json.loads(first_config)["mcpServers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${env:SIS_PORT}"
    assert mcp_config.os.environ["SIS_PORT"] == "8088"
    assert executed[-1] == [
        "cursor-agent",
        "--workspace",
        str(stick.resolve()),
        "--approve-mcps",
        "-p",
        "fix tests",
    ]


def read_toml(path):
    return tomllib.loads(path.read_text())


def test_grok_mcp_config_uses_env_interpolation_for_sis_port():
    servers = grok_mcp_config()["mcp_servers"]

    assert servers["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert "smalltalk-validator" in servers


def test_grok_mcp_config_merges_into_existing_servers_without_dropping_them():
    existing = {
        "mcp_servers": {
            "filesystem": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "."]},
            "smalltalk-interop": {"command": "other", "env": {"SIS_PORT": "9999"}},
        },
        "permission": {"allow": ["Bash(git *)"]},
    }

    merged = grok_mcp_config(existing=existing)

    assert merged["permission"] == existing["permission"]
    assert merged["mcp_servers"]["filesystem"] == existing["mcp_servers"]["filesystem"]
    assert merged["mcp_servers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert "smalltalk-validator" in merged["mcp_servers"]


def test_write_grok_mcp_config_preserves_existing_project_servers_and_warns(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    path = workdir / ".grok" / "config.toml"
    path.parent.mkdir(parents=True)
    path.write_text('[mcp_servers.my-server]\ncommand = "true"\n\n[permission]\nallow = ["Bash(git *)"]\n')

    write_grok_mcp_config(workdir)

    config = read_toml(path)
    assert config["mcp_servers"]["my-server"] == {"command": "true"}
    assert config["permission"]["allow"] == ["Bash(git *)"]
    assert config["mcp_servers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    warning = capsys.readouterr().err
    assert "SIS_PORT=${SIS_PORT}" in warning
    assert "smalltalk servers will not start" in warning


def test_write_grok_mcp_config_keeps_comments_and_other_tables(tmp_path):
    workdir = tmp_path / "Stick"
    path = workdir / ".grok" / "config.toml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "# Grok project config\n"
        "[mcp_servers.filesystem]\n"
        'command = "npx"  # keep this comment\n'
        "\n"
        "[mcp_servers.smalltalk-interop]\n"
        'command = "other"\n'
        "\n"
        "[permission]\n"
        'allow = ["Bash(git *)"]  # git is fine\n'
    )

    write_grok_mcp_config(workdir)
    first = path.read_text()
    write_grok_mcp_config(workdir)

    text = path.read_text()
    assert text == first
    assert "# Grok project config" in text
    assert 'command = "npx"  # keep this comment' in text
    assert 'allow = ["Bash(git *)"]  # git is fine' in text
    assert 'command = "other"' not in text
    config = read_toml(path)
    assert config["mcp_servers"]["filesystem"]["command"] == "npx"
    assert config["mcp_servers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert config["permission"]["allow"] == ["Bash(git *)"]


def test_write_grok_mcp_config_does_not_warn_when_unchanged(tmp_path, capsys):
    workdir = tmp_path / "Stick"
    write_grok_mcp_config(workdir)
    capsys.readouterr()

    write_grok_mcp_config(workdir)

    assert capsys.readouterr().err == ""


def test_write_grok_mcp_config_roundtrips_nested_env_tables_written_by_grok(tmp_path):
    workdir = tmp_path / "Stick"
    path = workdir / ".grok" / "config.toml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "[mcp_servers.filesystem]\n"
        'command = "npx"\n'
        'args = ["-y", "@modelcontextprotocol/server-filesystem", "."]\n'
        "enabled = true\n"
        "\n"
        "[mcp_servers.filesystem.env]\n"
        'API_KEY = "${MY_API_KEY}"\n'
    )

    write_grok_mcp_config(workdir)

    config = read_toml(path)
    assert config["mcp_servers"]["filesystem"]["env"]["API_KEY"] == "${MY_API_KEY}"
    assert config["mcp_servers"]["smalltalk-interop"]["command"] == "uvx"


def test_write_grok_mcp_config_roundtrips_permission_rule_tables(tmp_path):
    workdir = tmp_path / "Stick"
    path = workdir / ".grok" / "config.toml"
    path.parent.mkdir(parents=True)
    path.write_text('[[permission.rules]]\naction = "allow"\ntool = "bash"\npattern = "git *"\n')

    write_grok_mcp_config(workdir)

    assert read_toml(path)["permission"]["rules"] == [{"action": "allow", "tool": "bash", "pattern": "git *"}]


def test_write_grok_mcp_config_refuses_symlinked_directory_leading_outside(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "config.toml").write_text("")
    (workdir / ".grok").symlink_to(outside)

    with pytest.raises(FileExistsError, match="symlink"):
        write_grok_mcp_config(workdir)

    assert (outside / "config.toml").read_text() == ""


def test_grok_command_sets_cwd_and_trusts_the_project_unless_already_trusted(tmp_path):
    workdir = tmp_path / "Stick"

    assert grok_command(workdir, ["-p", "fix tests"]) == [
        "grok",
        "--cwd",
        str(workdir),
        "--trust",
        "-p",
        "fix tests",
    ]
    assert grok_command(workdir, ["--trust", "-p", "fix tests"]) == [
        "grok",
        "--cwd",
        str(workdir),
        "--trust",
        "-p",
        "fix tests",
    ]
    assert grok_command(workdir, ["-p", "explain --trust"]) == [
        "grok",
        "--cwd",
        str(workdir),
        "--trust",
        "-p",
        "explain --trust",
    ]
    assert grok_command(workdir, ["--", "--trust", "the prompt"]) == [
        "grok",
        "--cwd",
        str(workdir),
        "--trust",
        "--",
        "--trust",
        "the prompt",
    ]


def test_launch_grok_defaults_workdir_to_cwd(layout, monkeypatch, capsys, tmp_path):
    executed = []
    workdir = tmp_path / "cwd-project"
    workdir.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "getcwd", lambda: str(workdir))

    launch_grok(layout, 1, ["-p", "/st-eval Smalltalk version"])

    err = capsys.readouterr().err
    assert "pds slot 1 up" in err
    assert "merged smalltalk MCP servers" in err
    assert read_toml(workdir / ".grok" / "config.toml") == grok_mcp_config()
    assert mcp_config.os.environ["SIS_PORT"] == "8087"
    assert executed[0] == [
        "grok",
        "--cwd",
        str(workdir.resolve()),
        "--trust",
        "-p",
        "/st-eval Smalltalk version",
    ]


def test_launch_grok_with_workdir_keeps_env_interpolation_for_each_slot(layout, monkeypatch, tmp_path):
    executed = []
    stick = tmp_path / "Stick"
    stick.mkdir()
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))

    launch_grok(layout, 1, ["-p", "fix tests"], workdir=stick)
    assert mcp_config.os.environ["SIS_PORT"] == "8087"

    launch_grok(layout, 3, ["--trust", "-p", "fix tests"], workdir=stick)

    config = read_toml(stick / ".grok" / "config.toml")
    assert config["mcp_servers"]["smalltalk-interop"]["env"]["SIS_PORT"] == "${SIS_PORT}"
    assert mcp_config.os.environ["SIS_PORT"] == "8089"
    assert executed[-1] == ["grok", "--cwd", str(stick.resolve()), "--trust", "-p", "fix tests"]


def test_launch_claude_passes_sis_port_from_ports_file(layout, monkeypatch, tmp_path, claude_config_dir):
    (layout.slots_dir / "slot2").mkdir(parents=True)
    (layout.slots_dir / "slot2" / "ports.json").write_text('{"sis": 8188}')
    monkeypatch.delenv("SIS_PORT", raising=False)
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: None)
    monkeypatch.setattr(mcp_config.os, "chdir", lambda path: None)

    launch_claude(layout, 2, [], workdir=tmp_path)

    assert mcp_config.os.environ["SIS_PORT"] == "8188"
