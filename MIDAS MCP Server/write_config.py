"""Writes the connection settings for Claude Code and Codex with the paths of this PC. Holds no key."""
import json, os, sys
T = os.path.dirname(os.path.abspath(__file__)); py = os.path.join(T, '.venv', 'Scripts', 'python.exe'); sv = os.path.join(T, 'server.py'); env = {'MIDAS_BASE_URL': os.environ.get('MIDAS_BASE_URL') or 'INDIA', 'MIDAS_KEY_FROM_REGISTRY': '1', 'PYTHONUTF8': '1'}
json.dump({'mcpServers': {'midas-civil': {'command': py, 'args': [sv], 'env': env, 'timeout': 1200000}}}, open(os.path.join(T, '.mcp.json'), 'w', encoding='utf8'), indent=2)
q = lambda x: json.dumps(x)
open(os.path.join(T, 'codex_config.toml'), 'w', encoding='utf8').write('# Add these lines to the file .codex\\config.toml in your Windows user folder\n[mcp_servers.midas-civil]\ncommand = %s\nargs = [%s]\nenv_vars = ["MIDAS_MAPI_KEY", "LOCALAPPDATA"]\nstartup_timeout_sec = 30\ntool_timeout_sec = 1200\ndefault_tools_approval_mode = "writes"\n\n[mcp_servers.midas-civil.env]\n%s\n' % (q(py), q(sv), '\n'.join('%s = %s' % (k, q(v)) for k, v in env.items())))
print('Settings written: .mcp.json (Claude Code) and codex_config.toml (Codex)\n\nTo use the server in every Claude Code folder, run this once in PowerShell:\n\nclaude mcp add --scope user midas-civil %s -- "%s" "%s"' % (' '.join('--env %s=%s' % kv for kv in env.items()), py, sv))
