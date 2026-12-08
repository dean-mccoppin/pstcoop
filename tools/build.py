"""Build the PST:EE co-op override files.

Reads PST:EE's own UI.menu, plus the multiplayer menus and English UI strings
from the user's BG2:EE install, ports them to PST:EE and writes:
    <out>/UI.menu    PST UI + ported multiplayer menus + Multiplayer button
    <out>/M_COOP.lua support Lua + the UI strings the ported menus need

Nothing from BG2:EE is stored in this repo; it is read at build time.

Usage:
    python -I tools/build.py [--pst DIR] [--bg2 DIR] [--out DIR] [--install]
--install copies the output into <pst>/override (default --out is ./build).
"""
import argparse, os, re, shutil, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iekey  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PST = os.path.dirname(HERE)


def find_bg2():
    """BG2:EE install: $COOP_BG2_DIR, else the usual Steam / GOG folders on any drive.
    Pass --bg2 if it is somewhere else."""
    if os.environ.get('COOP_BG2_DIR'):
        return os.environ['COOP_BG2_DIR']
    name = "Baldur's Gate II Enhanced Edition"
    for drive in 'CDEFGH':
        for rel in (r'Program Files (x86)\Steam\steamapps\common', r'Program Files\Steam\steamapps\common',
                    r'SteamLibrary\steamapps\common', r'Steam\steamapps\common', 'GOG Games'):
            path = os.path.join(drive + ':\\', rel, name)
            if os.path.exists(os.path.join(path, 'chitin.key')):
                return path
    return None


DEFAULT_BG2 = find_bg2()

# BG2 art -> PST art. PST button BAMs have a single sequence and scale to the
# widget area, so every remapped button gets "sequence 0".
BUTTON_BAMS = {'GUIOSTCL', 'GUIOSTLM', 'GUIOSTSM', 'GUIOSTUL', 'GUIOSTUM', 'GUIOSTUR',
               'GUIBUTMT', 'STARTMBT'}
SMALL_BAMS = {'GUMPBUTX', 'GUIOSW', 'ROUNDBUT'}
DROP_BAMS = {'GUIRSP10', 'GUIDIFF'}
MOSAIC_FILL = 'fill 28 22 18 240'


def read_res(game, name, ext):
    """Return the bytes of resource name.ext (override first, then BIFs)."""
    ov = os.path.join(game, 'override', '%s.%s' % (name, ext))
    if os.path.exists(ov):
        return open(ov, 'rb').read()
    bifs, res = iekey.load_key(game)
    want = name.upper()
    for rname, typ, loc in res:
        if rname == want and iekey.TYPES.get(typ) == ext.lower():
            f, ent = iekey.bif_entries(os.path.join(game, bifs[loc >> 20]))
            off, size = ent[loc & 0x3fff]
            f.seek(off)
            return f.read(size)
    raise KeyError('%s.%s not found in %s' % (name, ext, game))


def extract_mp_block(bg2_ui):
    """BG2 UI.menu text from '--Multiplayer start.' to the end of menu MP_CHAT_OVERLAY
    (the engine sets that overlay as soon as the lobby opens)."""
    start = bg2_ui.index('--Multiplayer start.')
    m = re.search(r"name\s+[\"']MP_CHAT_OVERLAY[\"']", bg2_ui[start:])
    if not m:
        raise ValueError('MP_CHAT_OVERLAY menu not found')
    # walk braces from the 'menu {' that owns MP_CHAT_OVERLAY to its closing brace
    menu_pos = bg2_ui.rindex('menu', start, start + m.start())
    depth, i = 0, bg2_ui.index('{', menu_pos)
    while True:
        c = bg2_ui[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                break
        i += 1
    # the block starts inside a Lua section, so reopen one with a backtick
    return '`\r\n' + bg2_ui[start:i + 1] + '\r\n'


def port_block(block):
    lines = block.split('\r\n') if '\r\n' in block else block.split('\n')
    out = []
    pending_seq = 0  # remaining lines in which to rewrite a 'sequence' after a bam swap
    drop_after = 0   # remaining lines in which to drop sequence/frame after a dropped bam
    four_check = None
    for ln in lines:
        s = ln.strip()
        m = re.match(r"(\s*)(mosaic)\s+['\"]?(\w+)['\"]?\s*$", ln)
        if m:
            out.append(m.group(1) + MOSAIC_FILL)
            continue
        m = re.match(r"(\s*)bam\s+['\"]?(\w+)['\"]?\s*$", ln)
        if m:
            ind, name = m.group(1), m.group(2).upper()
            if name in BUTTON_BAMS:
                out.append(ind + 'bam NORMBUTT'); pending_seq = 4; continue
            if name in SMALL_BAMS:
                out.append(ind + 'bam ROUNDBUT'); pending_seq = 4; continue
            if name == '4CHECK':
                out.append(ind + 'bam ROUNDBUT'); four_check = ind; continue
            if name in DROP_BAMS:
                drop_after = 4; continue
        if pending_seq:
            pending_seq -= 1
            m = re.match(r"(\s*)sequence\b", ln)
            if m:
                out.append(m.group(1) + 'sequence 0'); pending_seq = 0; continue
        if four_check is not None:
            m = re.match(r'(\s*)sequence\s+lua\s+"(get4CheckFrame\(\d+\))"', ln)
            if m:
                out.append(m.group(1) + 'sequence 0')
                out.append(m.group(1) + 'glow lua "%s ~= 1"' % m.group(2))
                four_check = None; continue
        if drop_after:
            drop_after -= 1
            if re.match(r"\s*(sequence|frame)\b", ln):
                continue
        out.append(ln)
    text = '\r\n'.join(out)
    text = text.replace('connectionScreen:IsValidAddress(', 'coopIsValidAddress(')
    text = text.replace('connectionScreen:HasServiceProvider()', 'coopHasServiceProvider()')
    text = text.replace('connectionScreen:StopConnectingToProvider()', 'coopStopConnectingToProvider()')
    # BG2 falls back to the online lobby (provider 1) when you cancel the IP box.
    # That service is dead, so stay on TCP/IP.
    text = text.replace('chooseNetworkProtocol(1)', '-- PST co-op: stay on TCP/IP (online lobby is dead)')
    # Hosting a saved game: we are already on TCP/IP; re-selecting it right as hosting
    # starts was a crash suspect on the New Game path (see MP_DIFFICULTY_DONE).
    text = re.sub(r'(connectionIsHosting = true)\s*chooseNetworkProtocol\(2\)', r'\1', text)
    return text


PST_OVERRIDES_LUA = r'''`
-- PST-specific replacements for BG2 campaign handling in the ported menus.
function connectionGetGameType(slot)
	return "Planescape: Torment"
end
function matchMultiplayerGameType(gameVersion)
	e:GetObjectGame():SetCampaign('PST')
	e:CheckGUISong()
end
`
'''

# Added at the END of START_MAIN: later items draw on top and get clicks first
# (START_MAIN has a full-screen label that otherwise swallows them).
# Everything is guarded so the menu still works if M_COOP.lua failed to load.
MP_BUTTON = '''
	button
	{
		bam NORMBUTT
		sequence 0
		area 40 690 240 56
		text lua "(coopVersion and getUiString('MULTIPLAYER_BUTTON')) or 'MULTIPLAYER'"
		text style "button"
		action
		"
			if coopStartMultiplayer then
				coopStartMultiplayer()
			else
				coopDiagText = 'M_COOP.lua is not loaded'
			end
		"
	}
	label
	{
		area 4 4 360 90
		text lua "(coopVersion and ('co-op ' .. coopVersion .. ' loaded') or 'co-op: M_COOP.lua NOT LOADED') .. '\\n' .. (coopDiagText or '')"
		text style "normal"
		align left top
	}
'''


def menu_end(text, name):
    """Index of the closing brace of menu `name` (skips braces inside "..." scripts)."""
    m = re.search(r"name\s+['\"]%s['\"]" % name, text)
    i = text.rindex('menu', 0, m.start())
    i = text.index('{', i)
    depth, in_str = 0, False
    while True:
        c = text[i]
        if c == '"':
            in_str = not in_str
        elif not in_str and c == '{':
            depth += 1
        elif not in_str and c == '}':
            depth -= 1
            if depth == 0:
                return i
        i += 1


DIFFICULTY_KEYS = ['DIFFICULTY_LABEL_%s' % d for d in ('STORYMODE', 'NORMAL', 'CORERULES', 'HARD', 'INSANE')] + \
                  ['DIFFICULTY_DESCRIPTION_%s' % d for d in ('STORYMODE', 'NORMAL', 'CORERULES', 'HARD', 'INSANE')]


MP_DIFFICULTY_DONE = '''
			if coopLogDifficulty then coopLogDifficulty() end
			Infinity_PopMenu()
			Infinity_PopMenu()
			Infinity_PopMenu()
			Infinity_PopMenu()
			-- BG2 re-selects TCP/IP here; we are already on TCP/IP, and selecting it
			-- again while hosting starts is a crash suspect, so only set the flag.
			connectionIsHosting = true
			fromMultiPlayer = false
			mulitplayerPreexistingDifficulty = currentDifficulty
			coopLog('host: step', 'before OnNewGameButtonClick')
			connectionScreen:OnNewGameButtonClick()
			coopLog('host: step', 'after OnNewGameButtonClick')
		'''


def patch_difficulty(pst_ui):
    """PST's CHARGEN_DIFFICULTY is an unfinished copy of BG's (single player never
    shows it), but a multiplayer new game does. Fix its text and Done buttons."""
    start = pst_ui.index("name 'CHARGEN_DIFFICULTY'")
    start = pst_ui.rindex('menu', 0, start)
    end = menu_end(pst_ui, 'CHARGEN_DIFFICULTY')
    m = pst_ui[start:end]
    m = m.replace('text 13911', 'text lua "getUiString(\'COOP_DIFFICULTY_TITLE\')"')
    m = m.replace('text 15416', 'text "BACK_BUTTON"')
    m = re.sub(r'text (10264|11973)\b', 'text "DONE_BUTTON"', m)
    # Multiplayer Done: PST's copy calls an older engine path. Use BG2's hosting flow
    # (the lobby's NEW GAME button sets fromMultiPlayer and opens this menu).
    old = re.search(r'(enabled "fromMultiPlayer"\s*action\s*")([^"]*)(")', m)
    if not old:
        raise ValueError('CHARGEN_DIFFICULTY multiplayer button not found')
    m = m[:old.start(2)] + MP_DIFFICULTY_DONE.replace('\n', '\r\n') + m[old.end(2):]
    out = pst_ui[:start] + m + pst_ui[end:]
    # PST's WhoYouGonnaCall() recomputes fromMultiPlayer from engine states that are
    # still 0 on the connection screen, wiping the flag the lobby just set. Keep it.
    out = out.replace(
        'fromMultiPlayer = multiplayerScreen:GetEngineState() == 1',
        'fromMultiPlayer = fromMultiPlayer or multiplayerScreen:GetEngineState() == 1', 1)
    # drop BG2's Legacy of Bhaal mode from the difficulty list
    out = re.sub(r'[^\n]*DIFFICULTY_LABEL_LEGACYOFBHAAL[^\n]*\n', '', out, count=1)
    return out


def add_mp_button(pst_ui):
    m = re.search(r"name\s+'START_MAIN'", pst_ui)
    # merge our UI strings whenever the main menu opens (guarded)
    on = re.compile(r'onOpen\s*"', re.I).search(pst_ui, m.end())
    merge = '\r\n\t\tif coopMergeStrings then coopMergeStrings() end'
    pst_ui = pst_ui[:on.end()] + merge + pst_ui[on.end():]
    end = menu_end(pst_ui, 'START_MAIN')
    return pst_ui[:end] + MP_BUTTON.replace('\n', '\r\n') + pst_ui[end:]


def lua_str(v):
    # values come straight from BG2's Lua source, so they are already escaped
    return '"' + v + '"'


def needed_strings(block, pst_lang, bg2_lang):
    keys = set(re.findall(r"getUiString\(\s*['\"](\w+)['\"]\s*\)", block))
    keys |= set(re.findall(r'\btext\s+"([A-Z][A-Z0-9_]+)"', block))
    keys |= set(re.findall(r"\btooltip\s+\"([A-Z][A-Z0-9_]+)\"", block))
    keys.add('MULTIPLAYER_BUTTON')
    pst_keys = set(re.findall(r'^\s*(\w+)\s*=', pst_lang, re.M))
    bg2 = {}
    for k, v in re.findall(r'^\s*(\w+)\s*=\s*"((?:[^"\\]|\\.)*)"\s*,?', bg2_lang, re.M):
        bg2[k] = v
    for k, v in re.findall(r'^\s*(\w+)\s*=\s*(\d+)\s*,?', bg2_lang, re.M):
        bg2.setdefault(k, None)  # numeric strrefs point into BG2's dialog.tlk: unusable
    found, missing = {}, []
    for k in sorted(keys - pst_keys):
        if bg2.get(k) is not None:
            found[k] = bg2[k]
        else:
            missing.append(k)
    return found, missing


def lua_text_keys(block, keys):
    """text "KEY" / tooltip "KEY" are looked up when the menu file loads, before our
    strings exist. Rewrite the ones we supply to a draw-time getUiString() call."""
    def sub(m):
        kind, key = m.group(1), m.group(2)
        if key not in keys:
            return m.group(0)
        return '%s lua "getUiString(\'%s\')"' % (kind, key)
    return re.sub(r'\b(text|tooltip)\s+"([A-Z][A-Z0-9_]+)"', sub, block)


def read_tlk(path, refs):
    """Return {strref: text} for the given strrefs from a TLK V1 file."""
    d = open(path, 'rb').read()
    _sig, _lang, n, off = struct.unpack_from('<8sHII', d, 0)
    out = {}
    for i in refs:
        if i < n:
            _f, _snd, _vol, _pitch, so, ln = struct.unpack_from('<H8sIIII', d, 18 + i * 26)
            out[i] = d[off + so:off + so + ln].decode('utf-8', 'replace')
    return out


def resolve_strrefs(block, bg2_dir):
    """BG2 strrefs point at the wrong lines in PST's dialog.tlk. Replace them with BG2's
    English text (stored in coopTlk) at build time."""
    refs = set(int(x) for x in re.findall(r'Infinity_FetchString\((\d+)\)', block))
    refs |= set(int(x) for x in re.findall(r'\btext\s+(\d+)\b', block))
    tlk = read_tlk(os.path.join(bg2_dir, 'lang', 'en_US', 'dialog.tlk'), refs)
    block = re.sub(r'Infinity_FetchString\((\d+)\)', r'coopTlk[\1]', block)
    block = re.sub(r'\btext\s+(\d+)\b', r'text lua "coopTlk[\1]"', block)
    return block, tlk


def lua_quote(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"').replace('\r', '').replace('\n', '\\n') + '"'


def stub_menu(block, name):
    """Debug aid: replace menu `name` with a bare placeholder (keeps its onOpen)."""
    start = block.rindex('menu', 0, re.search(r"name\s+'%s'" % name, block).start())
    end = menu_end(block, name)
    on = re.search(r'onOpen\s*\n?\s*"([^"]*)"', block[start:end], re.I)
    body = ('menu\r\n{\r\n\tname \'%s\'\r\n\talign center center\r\n\tignoreesc\r\n'
            '\tonOpen "%s\r\n\t\tcoopLog(\'stub\', \'%s stub opened\')"\r\n'
            '\tlabel\r\n\t{\r\n\t\tarea 0 0 1024 768\r\n\t\tfill 28 22 18 240\r\n\t}\r\n'
            '\tlabel\r\n\t{\r\n\t\tarea 100 300 824 100\r\n\t\ttext lua "\'%s (stub) - coopStubFrames=\' .. coopStubTick()"\r\n'
            '\t\ttext style "title"\r\n\t}\r\n') % (name, on.group(1) if on else '', name, name)
    return block[:start] + body + block[end:]


def hook_menu_open(block, name, code):
    """Insert Lua `code` at the start of menu `name`'s onOpen script."""
    m = re.search(r"name\s+'%s'\s*\n(?:[^\n]*\n){0,3}?\s*onOpen\s*\n?\s*\"" % name, block, re.I)
    if not m:
        raise ValueError("%s onOpen not found" % name)
    return block[:m.end()] + '\r\n\t\t' + code + block[m.end():]


def hook_connection_open(block):
    """Fix up the provider state as soon as CONNECTION opens (online lobby is dead),
    and log when the lobby (MULTIPLAYER) opens."""
    # debug: log clicks on the lobby's character list
    block = block.replace(
        '\t\taction\r\n\t\t"\r\n\t\t\tif cellNumber == 1 then',
        '\t\taction\r\n\t\t"\r\n\t\t\tcoopLog(\'lobby click\', tostring(cellNumber) .. \' row \' .. tostring(selectedCharacter) .. \' text \' .. tostring(getMultiplayerCharacterButtonText(selectedCharacter)))\r\n\t\t\tif cellNumber == 1 then', 1)
    block = hook_menu_open(block, 'CONNECTION', 'coopUseTCPIP()')
    block = hook_menu_open(block, 'MULTIPLAYER', "coopLog('lobby', 'MULTIPLAYER onOpen'); coopLobbyFrames = 0")
    # debug: an invisible label whose text call logs the menu stack ~1s after opening
    m = re.search(r"name\s+'MULTIPLAYER'", block)
    end = menu_end(block, 'MULTIPLAYER')
    tick = '\r\n\tlabel\r\n\t{\r\n\t\tarea 0 0 1 1\r\n\t\ttext lua "coopLobbyTick()"\r\n\t}\r\n'
    if os.environ.get('COOP_PROBE'):
        # debug: full-screen invisible button on top; logs if the menu gets clicks at all
        tick += ('\tbutton\r\n\t{\r\n\t\tarea 0 0 1024 768\r\n\t\taction "coopLog(\'probe click\', '
                 'tostring(Infinity_GetClockTicks()))"\r\n\t}\r\n')
    block = block[:end] + tick + block[end:]
    return block


def patch_popup_info(pst_ui):
    """The engine shows "The multiplayer session has been terminated" in POPUP_INFO, which
    nothing closes on a screen change, so it stayed on top of every later screen until
    Done. Close it when the screen changes (coopPopupInfoTick) and on Escape."""
    start = re.search(r"name\s+'POPUP_INFO'", pst_ui).start()
    end = menu_end(pst_ui, 'POPUP_INFO')
    m = pst_ui[start:end]
    m = m.replace('\tmodal\r\n', '\tmodal\r\n\tonOpen "coopPopupScreen = nil"\r\n', 1)
    m, n = re.subn(r'(text "DONE_BUTTON"\r\n)', r'\1\t\ton escape\r\n', m, 1)
    # coopPopupText: lets M_COOP show its own message (the wrong-exe refusal)
    m, n2 = re.subn(r'text lua "Infinity_FetchString\(TEXT_popup_info\)"',
                    'text lua "coopPopupText or Infinity_FetchString(TEXT_popup_info)"', m, 1)
    m, n3 = re.subn(r'(\t\t\tInfinity_PopMenu\(\))', r'\t\t\tcoopPopupText = nil\r\n\1', m, 1)
    if 'onOpen' not in m or n != 1 or n2 != 1 or n3 != 1:
        raise ValueError('POPUP_INFO layout changed')
    m += '\tlabel\r\n\t{\r\n\t\tarea 0 0 1 1\r\n\t\ttext lua "coopPopupInfoTick()"\r\n\t}\r\n'
    return pst_ui[:start] + m + pst_ui[end:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pst', default=DEFAULT_PST)
    ap.add_argument('--bg2', default=DEFAULT_BG2)
    ap.add_argument('--out', default=os.path.join(HERE, 'build'))
    ap.add_argument('--install', action='store_true')
    ap.add_argument('--stub', action='append', default=[],
                    help='debug: replace this menu with a placeholder (repeatable)')
    a = ap.parse_args()
    if not a.bg2:
        sys.exit("BG2:EE not found: pass --bg2 \"<BG2:EE folder>\" or set COOP_BG2_DIR")

    # read vanilla PST UI from the BIFs (not override) so rebuilds stay clean
    pst_ui = read_res_vanilla(a.pst, 'UI', 'menu').decode('latin1')
    pst_lang = read_res_vanilla(a.pst, 'L_EN_US', 'lua').decode('latin1')
    bg2_ui = read_res(a.bg2, 'UI', 'menu').decode('latin1')
    bg2_lang = read_res(a.bg2, 'L_EN_US', 'lua').decode('latin1')

    block = port_block(extract_mp_block(bg2_ui))
    strings, missing = needed_strings(block, pst_lang, bg2_lang)
    block = lua_text_keys(block, set(strings) | set(missing))
    block = hook_connection_open(block)
    for name in a.stub:
        block = stub_menu(block, name)
    block, tlk = resolve_strrefs(block, a.bg2)
    for k in DIFFICULTY_KEYS:
        v = re.search(r'^\s*%s\s*=\s*"((?:[^"\\]|\\.)*)"' % k, bg2_lang, re.M)
        if v and not re.search(r'^\s*%s\s*=' % k, pst_lang, re.M):
            strings[k] = v.group(1)
    strings['COOP_DIFFICULTY_TITLE'] = 'Choose Difficulty'
    pst_ui = patch_difficulty(pst_ui)
    # automatic popup pauses -> coopUiTogglePause() (no-op in multiplayer, see M_COOP.lua)
    pst_ui, n_pause = re.subn(r'(if worldScreenWasPaused == false then\s*)worldScreen:TogglePauseGame\(true\)',
                              r'\1coopUiTogglePause()', pst_ui)
    print('auto-pause calls routed: %d' % n_pause)
    pst_ui = patch_popup_info(pst_ui)
    # conversations opened while paused: unpause in multiplayer (see coopDialogOpened)
    m = re.search(r"name\s+'WORLD_DIALOG'.*?onOpen\s*\"", pst_ui, re.S)
    assert m and m.end() - m.start() < 200, 'WORLD_DIALOG onOpen not found'
    pst_ui = pst_ui[:m.end()] + '\r\n\t\tcoopDialogOpened()' + pst_ui[m.end():]
    if os.environ.get('COOP_PAUSE_PROBE'):
        end = menu_end(pst_ui, 'WORLD_ACTIONBAR_LEFT')
        pst_ui = (pst_ui[:end] + '\r\n\tlabel\r\n\t{\r\n\t\tarea 0 0 1 1\r\n\t\ttext lua "coopPauseTick()"\r\n\t}\r\n'
                  + pst_ui[end:])
    if os.environ.get('COOP_TEST_CMD'):
        # test builds: command channel polled from the always-open left action bar
        end = menu_end(pst_ui, 'WORLD_ACTIONBAR_LEFT')
        pst_ui = pst_ui[:end] + '\r\n\tlabel\r\n\t{\r\n\t\tarea 0 0 600 14\r\n\t\ttext lua "coopTestTick()"\r\n\t\ttext style "normal"\r\n\t\ttext align left center\r\n\t}\r\n' + pst_ui[end:]
    if os.environ.get('COOP_WORLD_PROBE'):
        # debug: log party size while the in-game dialogue panel is open
        end = menu_end(pst_ui, 'WORLD_DIALOG')
        pst_ui = (pst_ui[:end] + '\r\n\tlabel\r\n\t{\r\n\t\tarea 0 0 1 1\r\n\t\ttext lua "coopWorldTick()"\r\n\t}\r\n'
                  + pst_ui[end:])
    ui = add_mp_button(pst_ui).rstrip() + '\r\n\r\n' + block + '\r\n' + PST_OVERRIDES_LUA.replace('\n', '\r\n')

    strings['MULTIPLAYER_BUTTON'] = strings.get('MULTIPLAYER_BUTTON', 'MULTIPLAYER')
    if 'MULTIPLAYER_BUTTON' in missing:
        missing.remove('MULTIPLAYER_BUTTON')
    lua = ['-- generated by pstcoop/tools/build.py; edit lua/M_COOP.lua instead', 'coopStrings = {']
    lua += ['\t%s = %s,' % (k, lua_str(v)) for k, v in sorted(strings.items())]
    lua += ['}', '', 'coopTlk = {']
    lua += ['\t[%d] = %s,' % (k, lua_quote(v)) for k, v in sorted(tlk.items())]
    lua += ['}', '']
    menus = sorted(set(re.findall(r"^\s*name\s+['\"]([A-Z][A-Z0-9_]+)['\"]", ui, re.M)))
    lua += ['coopAllMenus = {' + ', '.join("'%s'" % n for n in menus) + '}', '']
    if os.environ.get('COOP_POPUP_PROBE'):
        lua += ['coopPopupProbe = true', '']
    if os.environ.get('COOP_TEST_KILL'):
        lua += ['coopTestKill = true', '']
    if os.environ.get('COOP_TEST_CMD'):
        lua += ['coopTestCmd = true', '']
    lua.append(open(os.path.join(HERE, 'lua', 'M_COOP.lua'), encoding='utf-8-sig').read())

    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    open(os.path.join(a.out, 'UI.menu'), 'wb').write(ui.encode('latin1'))
    open(os.path.join(a.out, 'M_COOP.lua'), 'wb').write('\r\n'.join(lua).encode('latin1', 'replace'))
    print('UI.menu: %d bytes, backticks=%d (must be even)' % (len(ui), ui.count('`')))
    print('strings: %d copied from BG2, %d missing: %s' % (len(strings), len(missing), ' '.join(missing)))

    # dialogue retargeting: Protagonist -> LastTalkedToBy (see dlgpatch.py)
    import collections
    import dlgpatch
    bifs, res = iekey.load_key(a.pst)
    n_files = n_refs = n_kept = 0
    skip = dlgpatch.object_dialogs(a.pst, bifs, res)
    for name, typ, loc in res:
        if iekey.TYPES.get(typ) != 'dlg':
            continue
        f, ent = iekey.bif_entries(os.path.join(a.pst, bifs[loc >> 20]))
        off, size = ent[loc & 0x3fff]
        f.seek(off)
        data = f.read(size)
        new, n = dlgpatch.patch_dlg(data, collections.Counter(), name.upper() not in skip)
        if new:
            open(os.path.join(a.out, name + '.DLG'), 'wb').write(new)
            n_files += 1
            n_refs += n
        elif name.upper() in skip and dlgpatch.patch_dlg(data, collections.Counter())[0]:
            # v0.33 and older retargeted these area-object dialogues; ship the original
            # so installing over an old version replaces the broken override copy
            open(os.path.join(a.out, name + '.DLG'), 'wb').write(data)
            n_kept += 1
    print('dialogues: %d files retargeted (%d references), %d area-object dialogues '
          'restored to the original' % (n_files, n_refs, n_kept))

    # rebirth for player 2's Nameless One (see rebirth.py)
    import rebirth
    area_files = rebirth.make_area_files(a.pst, debug=bool(os.environ.get('COOP_SCRIPT_DEBUG')))
    for fname, blob in area_files.items():
        open(os.path.join(a.out, fname), 'wb').write(blob)
    open(os.path.join(a.out, rebirth.SPELL + '.SPL'), 'wb').write(
        rebirth.make_spell(read_res_vanilla(a.pst, 'SPPR502', 'spl')))
    print('rebirth: %d area files + %s.SPL' % (len(area_files), rebirth.SPELL))

    # Fortress relic cutscenes move every Nameless One, not only Player1 (see cutscenes.py)
    import cutscenes

    def read_bcs(name):
        try:
            return read_res_vanilla(a.pst, name, 'bcs')
        except KeyError:
            return None
    cut_files = cutscenes.make_files(read_bcs)
    for fname, blob in cut_files.items():
        open(os.path.join(a.out, fname), 'wb').write(blob)
    print('fortress cutscenes: %s' % ' '.join(sorted(cut_files)))
    # the ending: send the QuitGame values to every player (on top of the rebirth rules)
    ending, n_quit = cutscenes.patch_ending(area_files['AR1204.BCS'])
    assert n_quit == 2, 'AR1204.BCS: expected 2 QuitGame actions, found %d' % n_quit
    open(os.path.join(a.out, 'AR1204.BCS'), 'wb').write(ending)
    print('ending: %d QuitGame actions in AR1204.BCS also set synced globals' % n_quit)

    if a.install:
        ov = os.path.join(a.pst, 'override')
        os.makedirs(ov, exist_ok=True)
        for f in os.listdir(a.out):
            shutil.copy2(os.path.join(a.out, f), os.path.join(ov, f))
        print('installed %d files to %s' % (len(os.listdir(a.out)), ov))


def read_res_vanilla(game, name, ext):
    bifs, res = iekey.load_key(game)
    for rname, typ, loc in res:
        if rname == name.upper() and iekey.TYPES.get(typ) == ext:
            f, ent = iekey.bif_entries(os.path.join(game, bifs[loc >> 20]))
            off, size = ent[loc & 0x3fff]
            f.seek(off)
            return f.read(size)
    raise KeyError(name)


if __name__ == '__main__':
    main()
