# Burrowlight — Steam achievements

Create these in Steamworks (App Admin → Stats & Achievements). Use the **API name exactly as listed**: the game sends that string to `steamBridge.achieve(id)`.

| # | API name | Display name | Description |
|---|---|---|---|
| 1 | `night1` | First Light | Survive your first night. |
| 2 | `night5` | Halfway Down | Survive 5 nights in one game. |
| 3 | `win` | Rift Sealed | Win a game. |
| 4 | `win3` | Deeper Still | Win at Depth 3 or higher. |
| 5 | `win5` | Abyss Walker | Win at Depth 5. |
| 6 | `titan` | Titan Slayer | Defeat a Titan. |
| 7 | `queen` | Regicide | Defeat the Burrow Queen. |
| 8 | `colossus` | Colossus Down | Defeat the Rift Colossus. |
| 9 | `k100` | Centurion | Defeat 100 monsters in one game. |
| 10 | `k1000` | Exterminator | Defeat 1,000 monsters in total. |
| 11 | `bur50` | Pest Control | Defeat 50 Burrowers in total. |
| 12 | `chest` | Treasure Hunter | Open a chest. |
| 13 | `chest8` | Hoarder | Open 8 chests in one game. |
| 14 | `relic` | Relic Bearer | Find a perk in a chest. |
| 15 | `crystal` | Shiny | Mine your first Crystal. |
| 16 | `deep` | Magma Diver | Reach the Magma Depths. |
| 17 | `lava` | Hot Feet | Step in lava. |
| 18 | `t10` | Fortress | Have 10 defenses built at once. |
| 19 | `rail` | Big Gun | Buy the Railgun. |
| 20 | `chars` | Full Crew | Unlock every character. |
| 21 | `endless15` | Night Owl | Reach night 15 in endless mode. |
| 22 | `elite10` | Giant Slayer | Defeat 10 elite monsters in total. |
| 23 | `village` | Full House | Have all 5 villagers move in, in one game. |
| 24 | `home` | Home Sweet Home | Build every village decoration in one game. |
| 25 | `daily5` | Daily Digger | Survive 5 nights in a Daily Challenge. |
| 26 | `quest20` | Helping Hand | Complete 20 quests in one game. |
| 27 | `skin` | Dressed Up | Unlock a costume. |
| 28 | `finds` | Collector | Find every treasure in one world. |
| 29 | `bomb` | Demolition Crew | Break 150 blocks with bombs in total. |
| 30 | `master` | Master Builder | Give a turret a mastery. |
| 31 | `warden` | Ice Breaker | Defeat the Frost Warden. |
| 32 | `tyrant` | Fire Fighter | Defeat the Magma Tyrant. |
| 33 | `rift` | Into the Rift | Reach the Rift Depths. |
| 34 | `heart` | Heartbreaker | Destroy the Rift Heart. |
| 35 | `cursed3` | Curse Breaker | Win a Challenge game with 3 or more curses. |
| 36 | `weekly` | Weekly Warrior | Survive 10 nights in a Weekly Challenge. |
| 37 | `coop` | Better Together | Survive a night in a 2-player co-op game. |
| 38 | `hero10` | Seasoned | Reach Hero level 10. |
| 39 | `hero30` | Living Legend | Reach Hero level 30. |
| 40 | `legend` | Legendary | Own a Legendary item. |
| 41 | `pets` | Pet Collector | Own all 4 pets. |
| 42 | `missions` | Busy Day | Finish all 3 daily missions in one day. |
| 43 | `wyrm` | Wyrm Hunter | Defeat the Rift Wyrm. |
| 44 | `mender` | No More Healing | Defeat 25 Menders. |
| 45 | `fungal` | Spore Explorer | Reach the Fungal Caves. |

Translated names and descriptions for Steam's achievement localisation are in the game's language tables in `game/index.html`: keys `n_a_<api name>` (name) and `d_a_<api name>` (description) in `L.id`, `L.es` and `L.zh`.

Achievements are not given in Peaceful mode (no monsters). Achievements 22-32 were added in version 1.3, 33-36 in version 1.5 (Rift Depths, curses and the Weekly Challenge), 37-45 in version 1.7 (co-op, the Hero screen, daily missions, the new monsters and the Fungal Caves). The Hero achievements (38-41) count Hero level, gear and pets, which are kept across all modes, so they can also unlock from the Hero screen or at the start of a game for players who already qualify. Busy Day (42) unlocks only at the moment the third daily mission of a day is finished.
