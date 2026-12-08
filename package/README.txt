Planescape: Torment EE - Co-op Mod (0.37)
================================================================

Play Planescape: Torment: Enhanced Edition with a friend. Each of you plays your
own Nameless One in the same game: you explore Sigil together, talk to people,
fight, die and come back.

CONTENTS
  1. Quick start
  2. What you need
  3. Installing
  4. Connecting to each other
  5. Starting a new game
  6. Saving and continuing
  7. Playing together
  8. Troubleshooting
  9. Uninstalling
 10. What's new
 11. Known issues


1. QUICK START
--------------
  1. BOTH players: unzip so the "pstcoop" folder is inside the game folder (next
     to Torment.exe), then double-click pstcoop\install.bat.
  2. BOTH players: start the game with pstcoop\"Play Co-op.bat".
     Do NOT use the Play button in Steam or GOG Galaxy.
  3. Host: MULTIPLAYER > Cancel > Create New Game > CREATE GAME > NEW GAME.
  4. Friend: MULTIPLAYER > type the host's IP address > Done.
  5. Host: "Change Player" on slot 2 > pick your friend.
  6. Both: create your character, tick Ready. Host: START GAME.

To play over the internet you also need a way to connect (section 4).


2. WHAT YOU NEED
----------------
- Planescape: Torment: Enhanced Edition, version 3.1.4, on Windows.
  GOG and Steam both work (their game files are the same).
- BOTH players need the same game version and the same version of this mod.
- Turn off automatic updates for the game, so an update doesn't break the mod:
    GOG Galaxy: the game > Manage installation > Configure > untick auto-update
    Steam:      right-click the game > Properties > Updates
- On Steam, have Steam running before you start "Play Co-op.bat".


3. INSTALLING (both players)
----------------------------
1. Find your game folder (the folder with Torment.exe in it):
     GOG default:   C:\GOG Games\Planescape Torment - Enhanced Edition
     Steam default: C:\Program Files (x86)\Steam\steamapps\common\
                    Planescape Torment Enhanced Edition
     (Steam: right-click the game > Manage > Browse local files.)
2. Unzip the mod there, so you get <game folder>\pstcoop.
3. Close the game, then double-click pstcoop\install.bat.

What the installer does:
- Creates TormentCoop.exe next to Torment.exe. Your Torment.exe is NOT changed.
- Copies the mod files into the game's "override" folder. Any file of the same
  name that was already there is backed up first, and put back by uninstall.bat.

If it says MISMATCH, your game is not version 3.1.4: the engine fixes are
skipped, the rest is installed.
If it says it could not copy files (game under Program Files), right-click
install.bat and choose "Run as administrator".

ALWAYS start co-op with pstcoop\"Play Co-op.bat" (or TormentCoop.exe). The Play
button in Steam/GOG starts plain Torment.exe, which has none of the co-op fixes
and can crash in multiplayer, for example when you enter a new area.
Single player still works either way.

Other mods: this mod changes many dialogues and area scripts. Mods that change
the same files may not work together with it.


4. CONNECTING TO EACH OTHER
---------------------------
The game connects straight to the host's IP address. Same house, same network?
Use the host's local IP (run "ipconfig" on the host, e.g. 192.161.1.20) and skip
the rest of this section.

Over the internet, pick ONE of these:

A) VIRTUAL LAN - easiest, no router setup
   Both install the same free app (Tailscale, ZeroTier or Radmin VPN) and join
   the same network. The friend connects to the host's IP shown in that app.

B) PORT FORWARDING - only the host sets this up
   1. In your router settings, forward UDP port 47630 to your PC's local IP
      address (from "ipconfig"). If the router lets you, reserve that local IP
      for your PC so it doesn't change.
   2. The first time you host, Windows Firewall asks about TormentCoop.exe:
      click Allow (tick both private and public networks).
   3. Your friend connects to your PUBLIC IP (search "what is my IP" on the
      host PC). It can change, so check it before each session.
   Not working? Compare the WAN/Internet IP on your router's status page with
   "what is my IP". If they are different, your internet provider uses CGNAT
   and port forwarding can't work: use option A.


5. STARTING A NEW GAME
----------------------
1. Host: MULTIPLAYER (bottom-left of the main menu) > Cancel the IP box >
   Create New Game > CREATE GAME > NEW GAME > pick a difficulty > Done.
   You are now in the lobby.
2. Friend: MULTIPLAYER > type the host's IP address > Done.
   You must use DIFFERENT player names (the Player Name box), or joining is
   refused.
3. Host: click "Change Player" on slot 2 and give it to your friend.
4. Each player clicks CREATE CHARACTER on their own slot, spends all stat
   points, clicks Accept, then ticks Ready.
5. Host: START GAME.


6. SAVING AND CONTINUING
------------------------
- Only the host can save. Saves are on the host's PC in
  Documents\Planescape Torment - Enhanced Edition\mpsave
- To continue later:
  1. Host: MULTIPLAYER > Cancel the IP box > Create New Game > CREATE GAME >
     LOAD > pick the save > Load.
  2. Friend joins as in section 5.
  3. Host gives slot 2 to the friend with "Change Player" again. The characters
     already exist, so there is no character creation.
  4. Everyone ticks Ready, and the host also ticks Ready on every companion
     slot (Morte and the others). Then START GAME.


7. PLAYING TOGETHER
-------------------
WHO IS WHO
The host's game runs the world; the friend's game follows it. The host's
Nameless One (slot 1) is the story's main character: cutscenes and story events
revolve around him. The friend plays a second Nameless One in slot 2.
Each player moves their own Nameless One (click its portrait first).

TALKING
Whoever starts a conversation picks the replies, and their stats are the ones
checked. They get the XP. The other player sees the conversation too.
Some story triggers outside conversations only check the host's character. If
something doesn't happen for the friend, let the host's character do it.

SPELLS
Both players see every spell: the projectile, the animation and the sound,
including the full-screen ones.

DYING
When EITHER Nameless One dies, it works the normal Planescape way: the screen
fades and the whole party wakes up together at the wake-up spot (usually the
Mortuary), with the one who died back on his feet.

PAUSING
Either player can pause (Space or the clock button); it pauses both games.
Opening a container or an item description doesn't pause the game in co-op.
The friend can pause, talk, travel and use gold, also in games loaded from an
older save.

THE ENDING
Fort works for both players: either one can use the relics,
and both are moved when a relic scene starts and ends. Only the host's deaths
count against the Fort lives. Both players get the ending movies and
credits.

EMERGENCY TELEPORT (CHEAT CONSOLE)
If someone gets stuck, press Ctrl+Space in the game to open the console, select
your characters and type the area to move to, for example:
    C:MoveToArea("AR0202")
The console only moves the characters of the player who types it, so to move
both Nameless Ones, both players type it. The console's "Show cheats" panel
has a list of areas.
Cheats affect the whole game: agree on them first, and save before using them.


8. TROUBLESHOOTING
------------------
Friend can't connect
  - Both players started with "Play Co-op.bat", same game and mod version?
  - Different player names?
  - Over the internet: see section 4. A virtual LAN app is the quickest fix.

The game crashes when entering an area
  - You probably started plain Torment.exe. Use "Play Co-op.bat".

The friend's interface (buttons, cursor) is gone
  - The host saves, both quit to the main menu, and the host loads that save
    again (section 6).

Something in the story doesn't happen for the friend
  - Let the host's Nameless One do it (talk, use the object, walk there).

A game crashes
  - If the friend's game crashes, the host's game carries on and the host
    controls the friend's character. Host saves, both reload.
  - Please report it: what you were doing, plus the newest file in
    Documents\Infinity Engine - Enhanced Edition\crash
    on the PC that crashed.


9. UNINSTALLING
---------------
Close the game and double-click pstcoop\uninstall.bat. It removes
TormentCoop.exe and the mod files, and puts back anything the installer backed
up. Your saves are not touched.



11. KNOWN ISSUES
----------------
- Dying inside the Fortress with the new wake-up is not tested yet.
  Save before the Fortress. (Only the host's deaths count against its lives.)
- If the host gets the "Load / Leave Game" screen (a real game over), the
  friend's game can stay stuck in a cutscene: both quit and reload.
- In cutscenes that zoom the camera, player 2 sees the scene without the zoom.
- If player 2's interface is gone after loading a save inside the Fortress, the
  host should save and both reload (not reproduced yet; please report it).
- Multiplayer chat is disabled.
- Some lobby labels show placeholder text (EXPANSION_LABEL, class "Fighter").
