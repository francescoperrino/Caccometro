# Architecture

How the bot is built: what it talks to, its programs and modules, the path of a message, the database and the translations. For running it, see [CONTRIBUTING.md](../CONTRIBUTING.md) and [deployment.md](deployment.md).

## Views

Each view answers one question for one reader. The ones written by a script in `tools/` follow the code and a test fails when they are stale; the others are written by hand and change in the same pull request as the code they describe. Why these views and this style: [research/diagrams.md](research/diagrams.md).

| View | Question | Reader | Where |
| --- | --- | --- | --- |
| Context | Who and what does Caccometro talk to? | everybody | [below](#context) |
| Containers | Which programs and files make it up? | contributor, maintainer | [below](#containers) |
| Modules | What is in each file of the package? | contributor | [Modules](#modules) |
| Dependencies | Which module uses which? (generated) | contributor | [Dependencies between modules](#dependencies-between-modules) |
| Functions | What does each function do, who calls it? (generated) | contributor | [functions.md](functions.md) |
| Path of a message | What happens to an update? | contributor | [Path of a message](#path-of-a-message) |
| A 💩 and its conquest | How do two updates work together? | contributor | [A 💩 and its conquest](#a--and-its-conquest) |
| Use cases | Which calls and data does each command need? (generated) | contributor | [use_cases.md](use_cases.md) |
| Mini App | How does the page get its data safely? | contributor | [Mini App](#mini-app) |
| Database | What is stored, and how is it linked? | contributor, maintainer | [Database](#database) |
| Deployment | Where does it run? | maintainer | [deployment.md](deployment.md#production) |
| Operations | Deploy, backups, logs, releases | maintainer | [operations.md](operations.md) |
| How it works | What does a user do? | user | [README](../README.md#-how-to-use-it) |

## Context

The people of a group use Caccometro only through Telegram. The bot itself reaches Telegram and the OpenStreetMap tiles; the Mini App page also loads its libraries from a CDN. The maintainer works through GitHub and the HTTP API of the hosting.

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
flowchart LR
    accTitle: System context of Caccometro
    accDescr: The people of a group use Telegram, Telegram talks to Caccometro, Caccometro fetches map tiles, the Mini App loads libraries, the maintainer works through GitHub and the hosting
    people("👥 <b>People in a group</b><br/>Telegram app")
    maintainer("🧑‍💻 <b>Maintainer</b>")
    bot("💩 <b>Caccometro</b><br/>counts the 💩, replies,<br/>Mini App, conquest maps")
    telegram("✈️ <b>Telegram</b><br/>Bot API and the app<br/>that opens the Mini App")
    osm("🗺️ <b>OpenStreetMap</b><br/>map tiles")
    cdn("📦 <b>unpkg CDN</b><br/>Leaflet, Chart.js")
    github("🐙 <b>GitHub</b><br/>code, tests, releases")
    hosting("☁️ <b>Hosting</b><br/>web app, scheduled task,<br/>HTTP API")
    people -->|"💩, commands, locations"| telegram
    telegram -->|"updates, HTTPS webhook"| bot
    bot -->|"replies, photos, menus, Bot API"| telegram
    people -->|"Mini App page and API, HTTPS"| bot
    people -->|"Mini App libraries"| cdn
    people -->|"Mini App map tiles"| osm
    bot -->|"tiles of the images, HTTPS"| osm
    maintainer -->|"pull requests, releases"| github
    maintainer -->|"deploy, backups, logs: tools/"| hosting
    hosting -->|"runs"| bot
    classDef step fill:#fffaf3,stroke:#eadccb,stroke-width:2px,color:#3b2a1e
    classDef main fill:#2f4f8f,stroke:#2f4f8f,color:#fffaf3
    classDef person fill:#5c4f42,stroke:#5c4f42,color:#fffaf3
    class bot main
    class people,maintainer person
    class telegram,osm,cdn,github,hosting step
```

## Containers

One web app answers both Telegram and the Mini App; a scheduled task writes the midnight announcement with the same code. Each chat has its own SQLite file. Locally `python -m caccometro` replaces the webhook app with polling.

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
flowchart TD
    accTitle: Containers of Caccometro
    accDescr: Inside Caccometro the webhook app, the midnight task and the Mini App page, with one SQLite file per chat, the tile cache and the log
    telegram("✈️ <b>Telegram</b>")
    osm("🗺️ <b>OpenStreetMap</b>")
    subgraph system["💩 Caccometro"]
        web("🐍 <b>Webhook app</b><br/>Flask + caccometro, Python 3.10,<br/>one uWSGI process<br/>/webhook, /app, /api")
        task("🕛 <b>Midnight task</b><br/>python -m caccometro.announce<br/>every day at 22:00 UTC")
        page("📱 <b>Mini App page</b><br/>assets/webapp/index.html<br/>HTML and JavaScript in Telegram")
        db[("🗄️ <b>SQLite</b><br/>db/&lt;chat_id&gt;_bot_data.db<br/>one file per chat")]
        tiles[("🧩 <b>tile_cache/</b><br/>map tiles, 7 days")]
        log[("📜 <b>caccometro.log</b><br/>one line per update")]
    end
    telegram -->|"updates"| web
    web -->|"replies"| telegram
    telegram -->|"opens"| page
    page -->|"/api/chat, /api/period with initData"| web
    web -->|"counts, conquests, settings"| db
    task -->|"reads the counts"| db
    task -->|"announcement"| telegram
    web -->|"tiles"| tiles
    tiles -.->|"missing tiles"| osm
    web -->|"writes"| log
    task --> log
    classDef step fill:#fffaf3,stroke:#eadccb,stroke-width:2px,color:#3b2a1e
    classDef main fill:#2f4f8f,stroke:#2f4f8f,color:#fffaf3
    classDef person fill:#5c4f42,stroke:#5c4f42,color:#fffaf3
    classDef detail fill:#f7ecdc,stroke:#eadccb,color:#3b2a1e
    class telegram,osm person
    class web main
    class task,page step
    class db,tiles,log detail
```

## Modules

```
caccometro/           the bot, as a Python package
  __init__.py         version (__version__)
  __main__.py         python -m caccometro: start in polling mode
  config.py           environment variables, date formats, Italian time
  bot.py              python-telegram-bot Application, logging, send retries, command registration
  webhook.py          Flask app that receives the updates from Telegram (production)
  arguments.py        arguments of the commands: months, years, dates, the person a command refers to
  cmd_leaderboards.py /leaderboard_month, /leaderboard_year, /stats_month, /stats_year
  cmd_records.py      /records and /trophies
  cmd_counts.py       /add_poop, /remove_poop, /day_count, /last_poop and who may change a count
  cmd_conquests.py    /conquests
  cmd_settings.py     /start, /app, /language, /link_history
  messages.py         counting the 💩 in messages and stickers, conquests from locations
  chat.py             shared helpers on Telegram users and messages
  i18n.py             translations: the Italian sentences are the keys, one dictionary per language
  menus.py            command names and menu descriptions in both languages, menu of a chat
  database.py         SQLite database: schema, migration, queries
  model.py            data types shared by every layer: User
  analysis.py         records, streaks, statistics and forecasts (pure functions, no database)
  conquest.py         conquest game: h3 tiles, 15 minute window, ownership and king of the hill (pure functions)
  trophies.py         trophies: 15-day streaks, 💩 of the month and of the year, conquest seasons (pure functions)
  formatting.py       texts of /records, /trophies and the midnight announcement
  announce.py         midnight announcement of the 💩 of the month and, on 1 January, the picture of the year of the groups (scheduled task)
  charts.py           ranking and statistics charts (PNG in memory)
  maps.py             conquest maps over OpenStreetMap tiles (JPEG in memory, tile cache in tile_cache/)
  miniapp.py          Mini App: signed initData, membership checks, direct link, data of the map, seasons, records and periods
assets/webapp/        the Mini App page (static HTML and JavaScript, libraries from a CDN)
scripts/set_webhook.py registers the webhook on Telegram (once)
tools/                service scripts: deploy, database backups, log download and summary, bot version, command menus, README charts and maps, page of the replies, module diagram, pages of the functions and of the use cases
.githooks/            git hooks (pre-commit, commit-msg), enabled with core.hooksPath
.gitattributes        line endings of the .py files (CRLF) and of the hooks (LF)
tests/                pytest tests
.github/workflows/tests.yml CI: pytest on Python 3.10 on every pull request and every push to main
requirements.txt      bot dependencies (requirements-dev.txt: the test ones too)
wsgi.py               template of the WSGI file for the hosting
assets/               avatar, animation, fonts, medal images of the charts, README charts (screenshots/)
```

Every public function and class, with what it does and which modules use it, is in [functions.md](functions.md), written from the code by `tools/write_functions.py`; which of them each use case calls is in [use_cases.md](use_cases.md), written by `tools/write_use_cases.py`.

`analysis.py`, `trophies.py` and `conquest.py` do not touch the database or Telegram: they receive the counts and return records, statistics and trophies, which makes them the easiest parts to test.

`maps.py` draws the conquest maps: OpenStreetMap raster tiles fetched with `httpx` (User-Agent with the project name and repository, two attempts, 10 seconds for all the tiles of an image), kept 7 days in `tile_cache/` (at most 3000 files, the oldest dropped first), joined with Pillow and drawn with matplotlib in Web Mercator. The zoom around a conquest, the only map that follows the location, shows the real tiles (h3 resolution 6); `/conquests` shows fixed boxes: Lombardy at resolution 5, Italy at resolution 4 and the world at resolution 1, where a hexagon goes to the member holding most tiles inside it, on a tie the latest conqueror. When the tiles cannot be fetched, `maps.render` returns None and the reply goes out as text. `tools/sample_maps.py` draws the README maps (by hand: it needs the network).

## Dependencies between modules

Which module imports which, drawn from the code by `tools/draw_dependencies.py` (a test fails when it no longer matches). The arrows mostly go down: the Telegram code uses the replies, the replies use the rules, and the rules and the storage know nothing of Telegram. The `User` type lives in `model.py`, below the storage, so that the rules can use it without depending on the storage. A test fails when a module imports from a layer above its own.

<!-- drawn by tools/draw_dependencies.py: start -->
```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
flowchart TD
    accTitle: Dependencies between modules
    accDescr: Which module of caccometro imports which, in layers from the entry points down to the storage, with the number of names used
    subgraph start["🚪 Entry points"]
        __main__("<b>__main__.py</b>")
        webhook("<b>webhook.py</b>")
        announce("<b>announce.py</b>")
    end
    subgraph telegram["✈️ Telegram: updates, commands, Mini App"]
        bot("<b>bot.py</b>")
        cmd_leaderboards("<b>cmd_leaderboards.py</b>")
        cmd_records("<b>cmd_records.py</b>")
        cmd_counts("<b>cmd_counts.py</b>")
        cmd_conquests("<b>cmd_conquests.py</b>")
        cmd_settings("<b>cmd_settings.py</b>")
        arguments("<b>arguments.py</b>")
        messages("<b>messages.py</b>")
        chat("<b>chat.py</b>")
        menus("<b>menus.py</b>")
        miniapp("<b>miniapp.py</b>")
    end
    subgraph replies["💬 Replies: texts, charts, maps"]
        formatting("<b>formatting.py</b>")
        charts("<b>charts.py</b>")
        maps("<b>maps.py</b>")
    end
    subgraph rules["🧮 Rules: pure functions"]
        analysis("<b>analysis.py</b>")
        trophies("<b>trophies.py</b>")
        conquest("<b>conquest.py</b>")
    end
    subgraph storage["🗄️ Storage"]
        database("<b>database.py</b>")
    end
    subgraph types["🧱 Shared types"]
        model("<b>model.py</b>")
    end
    __main__ -->|"1"| bot
    analysis -->|"1"| model
    announce -->|"1"| bot
    announce -->|"2"| chat
    announce -->|"4"| database
    announce -->|"1"| formatting
    announce -->|"3"| miniapp
    announce -->|"4"| trophies
    arguments -->|"1"| chat
    arguments -->|"1"| database
    bot -->|"1"| cmd_conquests
    bot -->|"4"| cmd_counts
    bot -->|"4"| cmd_leaderboards
    bot -->|"2"| cmd_records
    bot -->|"4"| cmd_settings
    bot -->|"1"| menus
    bot -->|"2"| messages
    chat -->|"3"| database
    chat -->|"1"| model
    cmd_conquests -->|"1"| arguments
    cmd_conquests -->|"3"| chat
    cmd_conquests -->|"3"| conquest
    cmd_conquests -->|"2"| database
    cmd_conquests -->|"3"| formatting
    cmd_conquests -->|"6"| maps
    cmd_conquests -->|"2"| trophies
    cmd_counts -->|"2"| arguments
    cmd_counts -->|"3"| chat
    cmd_counts -->|"3"| database
    cmd_counts -->|"3"| formatting
    cmd_leaderboards -->|"5"| analysis
    cmd_leaderboards -->|"1"| arguments
    cmd_leaderboards -->|"2"| charts
    cmd_leaderboards -->|"4"| chat
    cmd_leaderboards -->|"6"| database
    cmd_leaderboards -->|"4"| formatting
    cmd_records -->|"4"| analysis
    cmd_records -->|"1"| arguments
    cmd_records -->|"3"| chat
    cmd_records -->|"3"| database
    cmd_records -->|"4"| formatting
    cmd_records -->|"1"| trophies
    cmd_settings -->|"2"| arguments
    cmd_settings -->|"4"| chat
    cmd_settings -->|"7"| database
    cmd_settings -->|"1"| menus
    cmd_settings -->|"1"| miniapp
    database -->|"1"| model
    formatting -->|"4"| analysis
    formatting -->|"1"| trophies
    maps -->|"8"| charts
    maps -->|"2"| conquest
    messages -->|"3"| chat
    messages -->|"4"| conquest
    messages -->|"6"| database
    messages -->|"2"| formatting
    messages -->|"2"| maps
    messages -->|"1"| menus
    messages -->|"1"| trophies
    miniapp -->|"9"| analysis
    miniapp -->|"2"| charts
    miniapp -->|"2"| conquest
    miniapp -->|"6"| database
    miniapp -->|"2"| maps
    miniapp -->|"4"| trophies
    trophies -->|"3"| analysis
    trophies -->|"1"| conquest
    webhook -->|"2"| arguments
    webhook -->|"3"| bot
    webhook -->|"1"| chat
    webhook -->|"3"| database
    webhook -->|"12"| miniapp
    classDef step fill:#fffaf3,stroke:#eadccb,stroke-width:2px,color:#3b2a1e
    classDef main fill:#2f4f8f,stroke:#2f4f8f,color:#fffaf3
    classDef person fill:#5c4f42,stroke:#5c4f42,color:#fffaf3
    class __main__,webhook,announce person
    class bot,cmd_leaderboards,cmd_records,cmd_counts,cmd_conquests,cmd_settings,arguments,messages,chat,menus,miniapp,formatting,charts,maps,analysis,trophies,conquest,database,model step
    class analysis,trophies,conquest main
```

An arrow goes from a module to the modules it imports; its number is how many names of the imported module it uses: functions, classes and constants (the functions and classes: [functions.md](functions.md), column Used by). Not drawn: `config.py`, `i18n.py`, imported by almost every module, and `__init__.py`, which holds only the version.

Import cycles: none.
<!-- drawn by tools/draw_dependencies.py: end -->

## Path of a message

From sending to reply. In production Telegram calls the webhook; locally the bot asks Telegram for the updates (polling). The bot asks only for messages (`allowed_updates`).

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
flowchart TD
    accTitle: Path of a message
    accDescr: From Telegram to the reply, secret token, duplicate check, then a count, a command or a location
    you("👤 <b>1. You</b><br/>write 💩, a command or a location")
    tg("✈️ <b>2. Telegram</b><br/>delivers the message")
    secret{"Right secret token?"}
    seen{"update_id new?<br/>(the last 500 are kept)"}
    kind{"What is it?"}
    poop("💩 <b>3. Count</b><br/>+1 on the day it was sent,<br/>Italian time; opens the<br/>15-minute window")
    cmd("📊 <b>3. Command</b><br/>a cmd_*.py module reads the database,<br/>computes with analysis.py<br/>and trophies.py")
    loc("📍 <b>3. Location</b><br/>messages.py conquers the tile<br/>if a 💩 came in the last 15 min,<br/>zoom map from maps.py")
    reply("💬 <b>4. Reply</b><br/>text or chart in the chat language;<br/>retrying request: up to 6 attempts")
    r403["403, dropped"]
    r200["200, ignored<br/>(Telegram sent it again)"]
    silent["no reply"]
    you --> tg
    tg -->|"production: webhook"| secret
    tg -->|"locally: polling"| kind
    secret -->|"no"| r403
    secret -->|"yes"| seen
    seen -->|"no"| r200
    seen -->|"yes"| kind
    kind -->|"💩 or 🚽"| poop
    kind -->|"command"| cmd
    kind -->|"location"| loc
    kind -->|"anything else"| silent
    poop --> reply
    cmd --> reply
    loc --> reply
    classDef step fill:#fffaf3,stroke:#eadccb,stroke-width:2px,color:#3b2a1e
    classDef main fill:#2f4f8f,stroke:#2f4f8f,color:#fffaf3
    classDef person fill:#5c4f42,stroke:#5c4f42,color:#fffaf3
    classDef check fill:#f7ecdc,stroke:#e0902b,stroke-width:2px,color:#3b2a1e
    classDef detail fill:#f7ecdc,stroke:#eadccb,color:#3b2a1e
    classDef alert fill:#e0902b,stroke:#e0902b,color:#3b2a1e
    classDef stop fill:#f3e4d0,stroke:#cbbca9,stroke-dasharray:4 3,color:#7a6a5c
    class you person
    class tg,cmd,loc,reply step
    class poop main
    class secret,seen,kind check
    class r403,r200,silent stop
```

- When an update is done, `bot.py` (the logging application class) writes one line: `Update <id> done: command=<English command, or message, sticker, location> chat=<private|group> ms=<duration> attempts=<requests to Telegram, retries included> outcome=<ok|lost|error>`. `lost` means the network gave up after all the attempts, `error` any other exception. In webhook mode the line covers the whole request, also the start of the Application (its `getMe` after a reload, with the retries), and is written even when the start fails. No names, no text: the nightly summary is built on this line.
- An error inside a command or the counting goes to the error handler of `bot.py` (logged with the traceback and the command): the webhook still answers 200, so Telegram does not send the update again. A 💩 is counted before the reply is sent, so a lost reply never loses the count.
- An error outside the handlers (for example the bot cannot start) makes the webhook answer 500. Telegram sends the update again later. The `update_id` is remembered once the Application has started, so a 💩 is never counted twice, and an update refused because the start failed is processed when it comes again.
- The retrying request class of `bot.py` waits 1, 2, 4, 8 and 16 seconds between the attempts. It does not retry timeouts and read errors, because the message may have already arrived.
- The webhook starts and stops the Application at every request: each Flask request has its own event loop.

## A 💩 and its conquest

The same path in time order, for a 💩 in a group followed by a location (production, webhook mode). Each update is a separate request: the database is what links the two.

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
sequenceDiagram
    accTitle: A poop and its conquest
    accDescr: A poop is counted and opens the window, then a location within 15 minutes conquers a tile and the bot answers with a map
    autonumber
    participant you as 👤 You
    participant tg as ✈️ Telegram
    participant hook as webhook.py
    participant bot as bot.py
    participant msg as messages.py
    participant db as database.py
    participant maps as maps.py
    rect rgb(255, 250, 243)
        you->>tg: 💩
        tg->>hook: POST /webhook with the secret token
        hook->>bot: process_update
        bot->>msg: handle_message
        msg->>db: add_count: one row on the day it was sent, with its time
        msg->>tg: reply: funny sentence, 💩 today, send your location
        hook-->>tg: 200
        you->>tg: 📍 location, within 15 minutes
        tg->>hook: POST /webhook
        hook->>bot: process_update
        bot->>msg: handle_message
        msg->>db: conquer: one transaction checks the window and saves the conquest on that 💩
        db-->>msg: previous owner and all the conquests of the chat
        msg->>maps: zoom_map: tiles around the conquest
        maps-->>msg: JPEG, or None without the map tiles
        msg->>tg: photo with 🚩, 🏠 or ⚔️, and 👑 if the king changed
        hook-->>tg: 200
    end
```

The window of each person is their latest 💩 with a time. A location conquers only while that 💩 is younger than 15 minutes and has no conquest yet, and the conquest is saved on it, so one 💩 gives one conquest. The tile belongs to the latest conquest saved for it, and the history is never reset.

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
stateDiagram-v2
    accTitle: Conquest window
    accDescr: A poop opens a 15 minute window, a location inside it conquers a new, defended or stolen tile, a location outside it conquers nothing
    direction LR
    closed: 🔒 No window
    open: ⏳ Window open, 15 minutes
    expired: ⌛ Expired, the old time stays
    pick: Whose tile?
    state pick <<choice>>
    newtile: 🚩 New tile
    defended: 🏠 Defended
    stolen: ⚔️ Stolen
    [*] --> closed
    closed --> open: 💩 message or sticker
    expired --> open: 💩
    open --> open: another 💩 starts the 15 minutes again
    open --> expired: 15 minutes pass
    closed --> closed: location, "first the 💩"
    expired --> expired: location, "first the 💩"
    open --> pick: location, window used up
    pick --> newtile: nobody's
    pick --> defended: already yours
    pick --> stolen: someone else's
    newtile --> closed
    defended --> closed
    stolen --> closed
```

Seasons are not drawn: they are calendar quarters computed from the dates of the conquests, with no state of their own (`trophies.season_results`).

## Mini App

<p align="center"><img src="images/mini_app_flow.svg" alt="How the Mini App works: you open it, Telegram signs who you are, the server checks signature, chat and membership, sends the data of that chat, the phone draws it" width="600"></p>

The Mini App (#79) is one static page, `assets/webapp/index.html`, served by Flask at `/app`, with its libraries from a CDN and no build step. It opens from the menu button of the private chat or from the button of `/app` in a chat (direct link `t.me/<bot>/app?startapp=<chat_id>`, already on that chat: groups accept only plain URL buttons; `BOT_USERNAME` keeps its `@` for the mention check, so the links drop it: phones answer "user not found" to `t.me/@<bot>`). The page asks the JSON API of `webhook.py` for the data:

- every call carries the signed `initData` in `Authorization: tma <initData>`; `miniapp.user_of` checks the signature with the bot token and refuses it after 24 hours (401);
- The membership check of `webhook.py` runs on the chat of every call: it must have a database (404 otherwise: the API never creates one) and the user must be a member: `getChatMember`, trusted for 5 minutes, refuses who left or was kicked (403); the private chat needs no check;
- `/api/chat?chat=<id>` sends what does not depend on a period: the bot version (shown at the bottom of every tab), the language and today's date of the chat; the conquest map (`miniapp.conquest_data`: for each h3 resolution from 7, the tiles, to 1, the world, the hexagons with their owner, the tiles each member holds and ever conquered inside and the outline computed with `h3`, plus names, ranking, king, current season and `seasons`, the conquests and the tiles held of every season from `miniapp._season_boards`); and the records and trophies of the group and of each person (`miniapp.records_data`, the same functions as `/records` and `/trophies`); `recaps`, the month just ended of the user who opens it from the 1st to the 7th, and the year just ended from the 1st to the 14th of January (`miniapp.recaps`, `analysis.recap`; #195). The saved locations never leave the server;
- `/api/period?chat=<id>&year=<YYYY>[&month=<MM>]` sends a month or a year (`miniapp.period_data`): the leaderboard with the forecast like `/leaderboard_month`, the statistics like `/stats_month` with the regularity of each person (`analysis.regularity`, see [the study](research/regularity_index.md)), and the counts of every day for the charts drawn by the page;
- `/api/recap?chat=<id>` draws the recap as a picture (`charts.generate_recap_image`, 1080x1350, on the background of the month or of the year in `assets/recap/`, `charts.RECAP_STYLE` picks the generated pictures or the drawn shapes): `GET` gives it to the page (`&year=1` for the year), which shows it as the last screen of the recap; with `POST` the bot sends it in that chat (the group, or the private chat with the bot), at most once every 30 seconds per person; 403 with `{"error": "start"}` when, in private, the user never started the bot, `{"error": "chat"}` when the bot cannot write in the group. `POST` with `&to=link` gives a link `/api/recap/<chat>.<user>.<kind>.<expiry>.<signature>.png` (kind 0 month, 1 year, 2 year of the group), signed with a key drawn from the bot token and valid 15 minutes, that serves the picture without initData as an attachment: Telegram's download (`downloadFile`, Bot API 8.0) needs it where the web view has no share sheet (Android); elsewhere the page shares the picture it already has with `navigator.share`. The midnight announcement of a new month carries a button with the direct link `startapp=<chat_id>_recap`, which opens the recap; on the 1st of January a second button, `_year`, opens the year, and in a group with a year to celebrate a row above them, `_group`, opens the year of the group (#234): `/api/chat` carries it in `recaps` (`group: true`, from `trophies.group_recap`, in the same days as the year, never in a private chat), `/api/recap?group=1` draws its picture (`charts.generate_group_recap_image`; `POST` without `to=link` answers 400, the announcement already sent the picture to the group),; the link of its download has kind 2. `/app/recap/<month>.jpg` serves the drawn backgrounds behind the screens of the recap.

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
---
flowchart TD
    accTitle: How the Mini App gets its data
    accDescr: The page calls the API with the signed initData, the server checks signature, chat and membership, then sends the data of the chat
    open("👤 <b>1. You open the Mini App</b><br/>menu button or /app")
    page("📄 <b>2. GET /app</b><br/>the static page")
    request("🔑 <b>3. GET /api/chat, then /api/period</b><br/>Authorization: tma initData")
    signed{"Signed by Telegram,<br/>younger than 24 h?"}
    known{"Chat with a database?"}
    member{"Private chat, or member?<br/>(getChatMember, kept 5 min)"}
    data("📦 <b>4. JSON from miniapp.py</b><br/>map, seasons, records, trophies<br/>or one month or year")
    draw("📱 <b>5. The page draws it</b><br/>Leaflet map, podiums, lists,<br/>Chart.js charts")
    e401["401: open it from the bot"]
    e404["404"]
    e403["403: not a member"]
    open --> page --> request --> signed
    signed -->|"no"| e401
    signed -->|"yes"| known
    known -->|"no"| e404
    known -->|"yes"| member
    member -->|"no"| e403
    member -->|"yes"| data --> draw
    classDef step fill:#fffaf3,stroke:#eadccb,stroke-width:2px,color:#3b2a1e
    classDef main fill:#2f4f8f,stroke:#2f4f8f,color:#fffaf3
    classDef person fill:#5c4f42,stroke:#5c4f42,color:#fffaf3
    classDef check fill:#f7ecdc,stroke:#e0902b,stroke-width:2px,color:#3b2a1e
    classDef detail fill:#f7ecdc,stroke:#eadccb,color:#3b2a1e
    classDef alert fill:#e0902b,stroke:#e0902b,color:#3b2a1e
    classDef stop fill:#f3e4d0,stroke:#cbbca9,stroke-dasharray:4 3,color:#7a6a5c
    class open person
    class page,request,draw step
    class data main
    class signed,known,member check
    class e401,e404,e403 stop
```

The page follows Telegram's light or dark mode and its back button; how it is organised and why is in [Mini App design](research/mini_app_design.md).

Each call holds the single worker of the web app like an update, and its calls to Telegram go through the retrying request class of `bot.py`.

## Database

One SQLite file per chat, `db/<chat_id>_bot_data.db`:

```mermaid
---
config:
  theme: base
  themeVariables:
    fontFamily: "Nunito, Segoe UI, Roboto, sans-serif"
    primaryColor: "#fffaf3"
    primaryTextColor: "#3b2a1e"
    primaryBorderColor: "#eadccb"
    secondaryColor: "#f7ecdc"
    tertiaryColor: "#f3e4d0"
    lineColor: "#7a6a5c"
    textColor: "#3b2a1e"
    edgeLabelBackground: "#fffaf3"
    clusterBkg: "#f3e4d0"
    clusterBorder: "#cbbca9"
    titleColor: "#5c4f42"
    noteBkgColor: "#f7ecdc"
    noteTextColor: "#3b2a1e"
    actorBkg: "#fffaf3"
    actorBorder: "#5c4f42"
    actorTextColor: "#3b2a1e"
    signalColor: "#7a6a5c"
    signalTextColor: "#3b2a1e"
    labelBoxBkgColor: "#f3e4d0"
    loopTextColor: "#3b2a1e"
    sequenceNumberColor: "#fffaf3"
    xyChart:
      plotColorPalette: "#2f4f8f"
  themeCSS: ".relationshipLabelBox, .relationshipLabelBox rect { opacity: 1 } .labelBkg { background-color: #fffaf3 }"
---
erDiagram
    accTitle: Database of a chat
    accDescr: The tables of the SQLite file of one chat and how they are linked
    users ||--o{ poops : "does"
    poops }o--|| user_count : "view: counted per day"
    poops |o--o| conquests : "view: rows with a conquest"
    users {
        INTEGER user_id PK "Telegram user ID"
        TEXT username "without @, may be missing"
        TEXT display_name "name shown in the messages"
    }
    poops {
        INTEGER id PK "order of insertion"
        INTEGER user_id "who"
        TEXT date "YYYY-MM-DD, Italian time"
        INTEGER ts "Unix time of the 💩, empty when unknown"
        INTEGER loc_ts "Unix time of the location, empty without a conquest"
        REAL lat "latitude of the conquest"
        REAL lon "longitude of the conquest"
        TEXT cell "h3 cell, resolution 7, of the conquest"
    }
    user_count {
        INTEGER user_id "view on poops"
        TEXT date "YYYY-MM-DD"
        INTEGER count "rows of that person and day"
    }
    conquests {
        INTEGER user_id "view on poops"
        INTEGER ts "loc_ts: Unix time of the location"
        TEXT cell "h3 cell"
        REAL lat "latitude"
        REAL lon "longitude"
        INTEGER id "the 💩, to break ties"
    }
    user_count_legacy {
        TEXT username "history by username"
        TEXT date "YYYY-MM-DD"
        INTEGER count "💩 of that day"
    }
    settings {
        TEXT key PK "language"
        TEXT value "it or en"
    }
```

- `poops` has one row per 💩, with the time it was sent (empty for the counts from before schema 5 and for `/add_poop`) and the conquest it made, if any. Two views keep the reads simple: `user_count (user_id, date, count)` counts the rows of each person and day, `conquests (user_id, ts, cell, lat, lon, id)` lists the rows with a conquest, `ts` being the time of the location.
- Every conquest is kept: the owner of a tile is its latest conquest, in the order of the locations; holdings and the king are replayed from the history (`conquest.holdings`). Latitude and longitude are kept so the resolution can change later.
- `/remove_poop` removes the latest 💩 of the day without a conquest; only when all of them have one it removes the latest, conquest included, and the reply says so.
- `settings` is created on the first choice made with `/language`: without the table the chat speaks Italian.
- `user_count_legacy` exists only in the chats migrated from the first version and empties as `/link_history` moves the history into `user_count`.
- The schema version is in `PRAGMA user_version` (5 today; 3 added `conquests` and `last_poop`, 4 recalculated every conquest at h3 resolution 7 from its latitude and longitude, 5 moved counts, conquests and open windows to `poops`). Each step starts by itself when the database is opened, inside its own `BEGIN IMMEDIATE`; the first one copies a legacy database to `db/<chat_id>_bot_data.db.v1.bak`. Schema 5 keeps the old tables as `user_count_v4`, `conquests_v4` and `last_poop_v4`, attaches every conquest to a 💩 of the same person on the day of the location (or the day before) and stops, changing nothing, if a count or a conquest differs afterwards.
- When a group becomes a supergroup, the database is renamed `db/<old>_bot_data.db` → `db/<new>_bot_data.db`. If the migration message arrives late and the new database already has counts, the two are merged (the 💩 of the old chat are added, with their conquests) and the old file stays as `<old>_bot_data.db.merged`. The migration also starts from the twin message in the old chat, so it gets two chances.

## Translations

`i18n.py` keeps the texts simple: the bot messages are written in Italian inside `tr("...")`, and each other language is a dictionary from the Italian sentence to its translation. The language of the chat is read once per update (`chat.register_sender`) and kept in a context variable, so every `tr()` of that update answers in it; the midnight announcement sets it for each chat. `tests/test_i18n.py` fails when a sentence has no translation.

A new language is one more dictionary in `i18n.py`, plus its name in `LANGUAGES` and its months in `MONTHS`.
