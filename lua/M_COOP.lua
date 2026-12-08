-- PST:EE co-op mod: Lua support for the multiplayer menus ported from BG2:EE.
-- Loaded automatically by INCLUDES.lua (it runs every M_*.lua after BGEE.lua).

coopVersion = "0.37"

-- BG2:EE's UI uses getUiString(); PST:EE's equivalent is t().
-- BG2 also supports <TOKEN> substitution, which PST lacks.
stringTokens = stringTokens or {}

function processStringTokensLua(s)
	for _, v in pairs(stringTokens) do
		s = string.gsub(s, v[1], v[2])
	end
	return s
end

function setStringTokenLua(name, value)
	for _, v in pairs(stringTokens) do
		if v[1] == name then
			v[2] = value
			return
		end
	end
	table.insert(stringTokens, {name, value})
end

function removeStringTokenLua(name)
	for i = 1, #stringTokens do
		if stringTokens[i][1] == name then
			table.remove(stringTokens, i)
			return
		end
	end
end

function getUiString(name)
	coopMergeStrings()
	local s = t(name)
	if #stringTokens > 0 and type(s) == "string" then
		s = processStringTokensLua(s)
	end
	return s
end

-- Copy our UI strings into uiStrings. The language file can replace uiStrings
-- wholesale (e.g. on a language change), so this is safe to call repeatedly.
function coopMergeStrings()
	if uiStrings == nil or coopStrings == nil then return end
	for k, v in pairs(coopStrings) do
		-- t() stores the key itself as a placeholder when a string is missing,
		-- so replace those placeholders too.
		if uiStrings[k] == nil or uiStrings[k] == k then
			uiStrings[k] = v
		end
	end
end

-- Engine methods BG2:EE v2.6 has but PST:EE v3.1.4 lacks.
-- Online matchmaking (GameSpy / Beamdog lobby) is dead, so we only support
-- direct TCP/IP connections.
function coopHasServiceProvider()
	return false
end

function coopIsValidAddress(addr)
	return addr ~= nil and string.find(addr, "^%s*[%w%.%-:]+%s*$") ~= nil
end

-- Service providers (CScreenConnection::SelectServiceProvider):
-- 1 = Jingle (Beamdog's online lobby, dead), 2 = TCP/IP, 3 = GameKit.
COOP_PROVIDER_TCPIP = 2

-- BG2's "Local network game" button: stop waiting on the online lobby and use TCP/IP.
function coopStopConnectingToProvider()
	connectionScreen:SelectServiceProvider(COOP_PROVIDER_TCPIP)
end

-- Called from CONNECTION's onOpen. Selecting a provider here does not stick: on its
-- first update the connection screen calls AutoSelectServiceProvider, which re-reads
-- [Multiplayer] 'Last Protocol Used' from Baldur.lua (1 = dead online lobby).
-- coopStartMultiplayer sets that to 2 before entering.
-- EngineActivated pushes the "finding devices" popup, then AutoSelectServiceProvider
-- pushes it again; the engine pops it once on success, leaving a stale copy behind
-- the IP box. Pop the first one here so exactly one remains for the engine to pop.
function coopUseTCPIP()
	coopLog('onOpen: waiting menu on stack', Infinity_IsMenuOnStack('CONNECTION_WAITING_FOR_PROVIDER'))
	Infinity_PopMenu('CONNECTION_WAITING_FOR_PROVIDER')
end

-- Overlays ---------------------------------------------------------------
-- In PST:EE's engine, while any overlay menu is set, uiEventMenuStack gives every
-- mouse event to the overlay and never to the menu stack (BG2's engine falls
-- through). The engine sets MP_CHAT_OVERLAY (via a Lua string) when the lobby
-- opens, which made the whole lobby unclickable. Ignore that overlay.
-- TODO: bring multiplayer chat back as a normal menu.
if coopRealSetOverlay == nil then coopRealSetOverlay = Infinity_SetOverlay end
function Infinity_SetOverlay(name)
	if name == 'MP_CHAT_OVERLAY' then
		coopLog('overlay', 'ignored MP_CHAT_OVERLAY')
		return
	end
	return coopRealSetOverlay(name)
end

-- Pause ------------------------------------------------------------------
-- PST's UI pauses the game whenever a popup (item/spell description, help, bottom
-- message) opens and toggles it again on close. In multiplayer each player's popups
-- send their own pause requests, which the host may refuse or throttle, so pause
-- state drifts apart between machines. build.py routes those automatic toggles here:
-- they still work in single player; in multiplayer only deliberate pauses (Space,
-- the pause button, the clock) toggle pause.
function coopUiTogglePause()
	if e:IsMultiplayer() then return end
	worldScreen:TogglePauseGame(true)
end

-- A conversation can start while the game is paused (e.g. talking to Dak'kon's
-- Unbroken Circle from the inventory). In multiplayer the replies then do nothing until
-- someone unpauses, so it looked broken. Called from WORLD_DIALOG's onOpen (not for the
-- dialog history view): unpause in multiplayer. Single player: unchanged.
function coopDialogOpened()
	if dialogViewMode or not e:IsMultiplayer() then return end
	local ok, paused = pcall(function() return worldScreen:CheckIfPaused() end)
	if ok and paused then
		coopLog('dialog', 'opened while paused: unpausing')
		worldScreen:TogglePauseGame(true)
	end
end

-- POPUP_INFO ------------------------------------------------------------
-- The engine shows "The multiplayer session has been terminated" in POPUP_INFO and
-- then changes screens; nothing closed the popup, so it sat on top of every later
-- screen until Done was clicked. Called every frame by a 1x1 label in POPUP_INFO:
-- remember the screen it is drawn on first, and close it once the screen changes.
-- (The first frame, not onOpen, because the engine can push it mid screen switch.)
coopPopupScreen = nil
function coopPopupInfoTick()
	local ok, screen = pcall(Infinity_GetCurrentScreenName)
	if not ok then return '' end
	if coopPopupScreen == nil then
		coopPopupScreen = screen
	elseif screen ~= coopPopupScreen then
		coopPopupScreen = nil
		Infinity_PopMenu('POPUP_INFO')
	end
	return ''
end

-- Debug (COOP_PAUSE_PROBE builds): called every frame from a 1x1 label in the left
-- action bar; logs each pause-state change with a clock timestamp. Infinity_Log goes
-- to the debug output (captured by tools/dbgview.ps1) on host and joiner alike.
coopPauseLast = nil
function coopPauseTick()
	local ok, paused = pcall(function() return worldScreen:CheckIfPaused() end)
	if ok and paused ~= coopPauseLast then
		coopPauseLast = paused
		local who = e:IsHosting() and 'HOST' or 'JOIN'
		local msg = string.format('COOPPAUSE %s %s t=%d', who, tostring(paused), Infinity_GetClockTicks())
		pcall(Infinity_Log, msg)
		coopLog('pause ' .. who, msg)
	end
	return ''
end

-- Diagnostics -----------------------------------------------------------
-- Results show on the main menu (coopDiagText) and are saved to Baldur.lua
-- under [Coop Debug], which is readable after the game exits.
coopDiagText = ""

function coopLog(key, value)
	value = tostring(value)
	coopDiagText = coopDiagText .. key .. ": " .. value .. "\n"
	-- Two game copies on one PC share Baldur.lua and each rewrites the whole file from
	-- its own memory, so in a multiplayer game only the host writes the log.
	local ok, joined = pcall(function() return e:IsMultiplayer() and not e:IsHosting() end)
	if ok and joined then return end
	pcall(Infinity_SetINIValue, 'Coop Debug', key, value)
end

-- Counts frames drawn by a stub menu; logs the first few so a crash can be placed
-- before or after the first frame.
coopStubFrames = 0
function coopStubTick()
	coopStubFrames = coopStubFrames + 1
	if coopStubFrames <= 3 or coopStubFrames % 100 == 0 then
		coopLog('stub frames', coopStubFrames)
	end
	return coopStubFrames
end

-- Log which menus are on the stack (coopAllMenus is generated by build.py).
function coopLogStack(tag)
	local open = {}
	for _, name in ipairs(coopAllMenus or {}) do
		if Infinity_IsMenuOnStack(name) then table.insert(open, name) end
	end
	coopLog('stack ' .. tag, table.concat(open, ' '))
end

-- Co-op: every joined player gets these permissions (indexes into
-- multiplayer.player[i].permissions): 0 gold, 1 area travel, 2 dialogue, 3 view
-- characters, 4 pause. 'Default Permissions' in the INI only covers players joining a
-- new game; a loaded save keeps the old per-slot permissions (no pause for player 2),
-- so the host switches missing ones on in the lobby.
COOP_GRANTED_PERMISSIONS = {0, 1, 2, 3, 4}
function coopGrantPermissions()
	if not (e:IsMultiplayer() and e:IsHosting()) then return end
	local changed = false
	for player = 2, 6 do
		local ok, perms = pcall(function() return multiplayer.player[player].permissions end)
		if ok and type(perms) == 'table' then
			local state = ''
			for _, p in ipairs(COOP_GRANTED_PERMISSIONS) do
				state = state .. (perms[p] == true and '1' or (perms[p] == false and '0' or '?'))
				if perms[p] == false then
					-- toggles the permission and sends it to the other players
					pcall(function() multiplayerScreen:OnPermissionButtonClick(player - 1, p) end)
					changed = true
				end
			end
			coopLog('permissions player ' .. player, state)
		end
	end
	-- saves the permissions with the game (CInfGame::SaveMultiPlayerPermissions)
	if changed then pcall(function() multiplayerScreen:OnDoneButtonClick() end) end
end

-- Called every frame by a label in the lobby; logs the menu stack once, ~1s in, and
-- grants co-op permissions about once a second.
coopLobbyFrames = 0
function coopLobbyTick()
	coopLobbyFrames = coopLobbyFrames + 1
	if coopLobbyFrames == 30 then coopLogStack('lobby') end
	if coopLobbyFrames % 60 == 15 then coopGrantPermissions() end
	return ''
end

-- Test builds only (COOP_TEST_CMD): run Lua from coopcmd-host.lua / coopcmd-join.lua in
-- the game folder, so two-window tests can drive the console without clicking. The
-- engine's Lua has no io/os library, so the file is read with dofile and never deleted:
-- it sets coopCmdSeq and defines coopCmd(); a new sequence number runs it once. The
-- result shows in the status label on the action bar.
coopCmdDone = 0
function coopRunTestCmd()
	local name = 'coopcmd-join.lua'
	local okh, hosting = pcall(function() return e:IsHosting() end)
	if okh and hosting then name = 'coopcmd-host.lua' end
	coopCmdSeq = nil
	if not pcall(dofile, name) or not coopCmdSeq or coopCmdSeq == coopCmdDone then return end
	coopCmdDone = coopCmdSeq
	local ok, res = pcall(coopCmd)
	coopTestRes = '#' .. tostring(coopCmdSeq) .. ' ' .. tostring(ok) .. ' ' .. tostring(res)
	-- host writes to the ini; the joiner's result only shows in the action bar label
	coopLog('cmd', coopTestRes)
end

coopTestFrames = 0
function coopTestTick()
	coopTestFrames = coopTestFrames + 1
	if coopTestCmd and coopTestFrames % 10 == 0 then pcall(coopRunTestCmd) end
	return 'T' .. coopTestFrames .. ' ' .. tostring(coopTestRes)
end

-- Called every frame by a 1x1 label in WORLD_DIALOG (debug): logs party size and
-- multiplayer state every ~2 seconds.
coopWorldFrames = 0
function coopWorldTick()
	coopWorldFrames = coopWorldFrames + 1
	-- debug (COOP_TEST_KILL builds): kill party slot 2 on the host to test rebirth
	if coopTestKill and coopWorldFrames == 150 and e:IsHosting() then
		local ok, err = pcall(function() C:Eval('Kill(Player2)') end)
		coopLog('test: Kill(Player2)', ok and 'ok' or err)
	end
	if coopWorldFrames == 5 then coopLogStack('world') end
	if coopTestKill and coopWorldFrames % 300 == 0 and e:IsHosting() then
		for _, v in ipairs({'COOPDBG_TICK', 'COOPDBG_DEAD', 'COOPDBG_NAME'}) do
			local ok, val = pcall(Infinity_GetScriptVarInt, v)
			coopLog('test: ' .. v .. ' @' .. coopWorldFrames, ok and tostring(val) or ('err ' .. tostring(val)))
		end
	end
	if coopWorldFrames % 60 == 1 then
		coopLog('world: characters', Infinity_GetNumCharacters())
		coopLog('world: multiplayer/hosting', tostring(e:IsMultiplayer()) .. '/' .. tostring(e:IsHosting()))
		coopLog('world: frame', coopWorldFrames)
	end
	return ''
end

function coopLogDifficulty()
	coopMergeStrings()
	coopLog('difficulty: multiplayerScreen state', multiplayerScreen:GetEngineState())
	coopLog('difficulty: createCharScreen state', createCharScreen:GetEngineState())
	coopLog('difficulty: IsMultiplayer', e:IsMultiplayer())
end

function coopStartMultiplayer()
	coopDiagText = ""
	coopLog('coop version', coopVersion)
	-- (v0.2-0.5 pushed every MP menu here to check it loaded; all load fine, and
	-- running CONNECTION's onOpen on the start screen interfered with the engine.)
	-- Make the engine auto-select TCP/IP instead of the dead online lobby.
	Infinity_SetINIValue('Multiplayer', 'Last Protocol Used', tostring(COOP_PROVIDER_TCPIP))
	-- Co-op: joining players get every permission (dialogue, area travel, shops,
	-- pause, gold, ...). The engine default '00000001' blocks starting conversations.
	Infinity_SetINIValue('Multiplayer', 'Default Permissions', '11111111')
	-- Cheat console (Ctrl+Space) for both players, e.g. an emergency C:MoveToArea.
	-- The engine only checks 'Cheats' (read by LoadOptions when the game starts or
	-- loads); there is no multiplayer block on the console or its commands.
	Infinity_SetINIValue('Game Options', 'Cheats', '1')
	-- debug (COOP_POPUP_PROBE builds): the first click only shows the "session
	-- terminated" popup; the second click switches screens and it should close itself
	if coopPopupProbe then
		coopPopupProbe = false
		TEXT_popup_info = 69365
		Infinity_PushMenu('POPUP_INFO')
		return
	end
	local ok, err = pcall(function() startEngine:OnMultiPlayerButtonClick() end)
	coopLog('OnMultiPlayerButtonClick', ok and 'ok' or err)
	coopLog('screen', Infinity_GetCurrentScreenName())
	coopLog('CONNECTION on stack', Infinity_IsMenuOnStack('CONNECTION'))
end

coopMergeStrings()
