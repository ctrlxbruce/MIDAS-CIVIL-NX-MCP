"""Adds this server to the Codex settings of this Windows user. Keeps a backup; touches only its own marked block. Holds no key."""
import os, re, sys, time, tomllib
HERE = os.path.dirname(os.path.abspath(__file__)); A = '# >>> midas-civil (added by INSTALL.bat)'; Z = '# <<< midas-civil'

def main():
    f = os.path.join(os.environ.get('CODEX_HOME') or os.path.join(os.path.expanduser('~'), '.codex'), 'config.toml')
    new = '\n'.join(l for l in open(os.path.join(HERE, 'codex_config.toml'), encoding='utf8').read().splitlines() if not l.startswith('#')).strip()
    old = open(f, encoding='utf-8-sig').read() if os.path.isfile(f) else ''
    try: before = tomllib.loads(old)
    except tomllib.TOMLDecodeError as e: sys.exit('Codex settings were not changed: %s has an error (%s). Correct it and run INSTALL.bat again.' % (f, e))
    rest = re.sub(re.escape(A)+r'.*?'+re.escape(Z)+r'\n?', '', old, flags=re.S).rstrip()
    if 'midas-civil' in tomllib.loads(rest).get('mcp_servers', {}):
        sys.exit('Codex settings were not changed: %s already has a server midas-civil that was added by hand. Delete those lines and run INSTALL.bat again.' % f)
    text = (rest+'\n\n' if rest else '')+A+'\n'+new+'\n'+Z+'\n'; after = tomllib.loads(text)
    for d in (before, after): d.get('mcp_servers', {}).pop('midas-civil', None); d.get('mcp_servers') or d.pop('mcp_servers', None)
    if before != after: sys.exit('Codex settings were not changed: other settings would have been affected.')
    if text == old: print('Codex already has this server: '+f); return
    os.makedirs(os.path.dirname(f), exist_ok=True)
    if old:
        b = f+time.strftime('.backup_%Y%m%d-%H%M%S'); open(b, 'w', encoding='utf8').write(old); print('Backup of the old settings: '+b)
    open(f+'.new', 'w', encoding='utf8').write(text); os.replace(f+'.new', f); print('Server midas-civil added to Codex: '+f)
main()
