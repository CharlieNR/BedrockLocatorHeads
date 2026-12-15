# BedrockLocatorHeads

A Minecraft **Bedrock** add-on that replaces the coloured player dots on the **Locator Bar** with each player's **head**.

Needs Minecraft Bedrock **26.20 or newer** (Script API `@minecraft/server` 2.8.0). No experimental toggles needed.

---

## The easy way (about 2 minutes, nothing to install)

1. **Open the builder:** <https://charlienr.github.io/BedrockLocatorHeads/>
   *(or download [`index.html`](index.html) and open it in any browser).*
2. **Type each player's gamertag** and press **Add**. Their head appears in the list. You can paste several at once, separated by commas.
3. **Press Build.** You get `LocatorHeads.mcaddon`.
4. **Open that file.** Minecraft opens and imports it.
   - **Windows / Android:** just open it.
   - **iPhone / iPad:** tap the download → Share → **Minecraft**.
5. **Turn it on in your world:** Edit world → **Behavior Packs** → activate **Locator Heads (BP)** (the resource pack comes with it).
6. **Play.** Players with a head show their head on the Locator Bar. Anyone else keeps a normal dot.

To add someone later: type everyone again, build, and import the new file. If the world still shows old heads, remove the pack from the world and add it again.

### "Not in the GeyserMC database"?

Skins are looked up in the free [GeyserMC](https://geysermc.org) skin database — the same source most "Bedrock skin by gamertag" websites use. It only knows players who have **joined any Geyser-powered Java server at least once** (for example many public crossplay servers). If a player isn't found:

- Have them join a Geyser-powered server once, wait a minute, then try again, **or**
- Get their skin as a PNG and use **"Or upload skin PNG files instead"** on the builder page.

The gamertag is not case-sensitive.

---

## Why can't it be done entirely inside Minecraft?

Bedrock doesn't allow it:

- **Add-on scripts can't read anyone's skin.** There is no Script API for it.
- **Add-ons can't load new pictures while the game is running.** Every texture has to be inside the resource pack before the world loads.
- **Add-ons can't go online** (except on a dedicated server), so the game can't look up a gamertag itself.

So the heads have to be baked into the pack *before* you import it — that is what the builder does. Everything after importing (matching heads to players, updating as people join and leave) is automatic inside Minecraft.

---

## Getting skin files

Only needed when the gamertag lookup can't find someone.

| Your situation | How to get the PNG |
|---|---|
| You made the skin yourself / downloaded it | You already have the PNG. |
| Java Edition player | Download it from a skin site using their username, or use the Python builder's `--fetch` (below). |
| Bedrock Character Creator / Persona skin | No PNG exists — use the gamertag lookup (see above). |
| Marketplace skin pack | Encrypted — not possible. |

---

## In-game command (optional)

Operators can fine-tune things with `/locatorbar`:

| Command | What it does |
|---|---|
| `/locatorbar list` | Shows which heads are in the pack and who's using which |
| `/locatorbar set <player> <head>` | Gives a player a specific head (if the file name didn't match their gamertag) |
| `/locatorbar clear <player>` | Back to automatic name matching |
| `/locatorbar size <0.05–1.0>` | Icon size (default 0.5) |
| `/locatorbar refresh` | Rebuilds every icon |

Settings are saved in the world.

If you see **both** dots and heads, run `/gamerule playerWaypoints off` once.

---

## Advanced: Python builder (can download skins by name)

macOS / Linux:
```bash
python3 -m pip install Pillow
python3 build_addon.py --fetch "Gamertag1" "Gamertag2"
```
Windows (PowerShell):
```bash
py -m pip install Pillow
py build_addon.py --fetch "Gamertag1" "Gamertag2"
```

- `--fetch` tries the GeyserMC lookup (Bedrock gamertags) and then Mojang (Java usernames). Downloaded skins are saved in `skins/`.
- You can also just put PNGs in `skins/` (file name = gamertag) and run `build_addon.py` with no arguments.
- Output: `dist/LocatorHeads.mcaddon`.

---

## How it works

- `template/BP/scripts/main.js` turns off the vanilla player dots and gives every player a `PlayerWaypoint` whose icon is `textures/locator_heads/<head id>.png`.
- A **head ID** is the gamertag in lower case with anything other than letters, numbers and `_` replaced by `_` — `Cool Player#2` → `cool_player_2`.
- Each build's version is the UTC date and time (`YY.MMDD.HHMM`, e.g. `26.1215.1432`), so Minecraft always treats a new build as newer. Bedrock rejects version numbers above 65535, which is why seconds aren't included: two builds in the same minute get the same version, so wait a minute before rebuilding if you need the game to pick up a change.

### For developers

- `index.html` contains copies of the files in `template/`. After editing anything there, run:
  ```bash
  python3 tools/sync_web_builder.py
  ```
- To publish the builder: repository **Settings → Pages → Deploy from a branch → `main` / root**.

## Known unknowns

This hasn't been tested inside Minecraft yet. If something looks off, these are the likely spots:

- **Icon size** — what the size value means on screen isn't documented. Adjust with `/locatorbar size`.
- **Blank heads** — would mean the game wants the texture path written differently (currently without `.png`).
- **Vanilla dots still showing** — run `/gamerule playerWaypoints off` manually.
