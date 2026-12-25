# CreatrTools

An app for creators that runs on their own computer. It subtitles long videos and turns them into shorts.

- **Subtitle an edited video.** You get the whole video with subtitles (`long.mp4`, and `long.srt` to upload beside the original). It can also find shorts in it.
- **Cut shorts from a stream.** For a full VOD, even of hours. It listens in parts of 10 minutes and shows the best moments as it goes. If it is stopped, it carries on from the last part. Tick the moments you like to export them as shorts, or to join them into one long, wide video with subtitles.

Shorts are vertical, from the moments it recommends or any part you choose. You look first, and only what you tick is rendered. Swearing is bleeped and masked unless you turn that off. To check the subtitles, go from one unsure word to the next with Enter; a word you fix can be changed everywhere, and in every later video.

It costs nothing to run. Claude can help choose clips, if the user wants it, in one of two ways:

- **Copy and paste.** The app writes a prompt, and the user pastes it in their own Claude and its answer back in the app. Works with any Claude plan.
- **With an API key.** The app asks Claude by itself, billed to the user's own Anthropic API key, which Windows keeps in its password store. Max, Ultra and Team plans [include monthly API credits](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans). The model it uses needs 30-day data retention on the account.

There is no "log in with Claude": Anthropic does not allow that in other apps.

## Run it

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and ffmpeg (`winget install ffmpeg`).

    uv venv
    uv pip install -r requirements.txt
    .venv/Scripts/python main.py

Add `--browser` to use it in a browser.

To work on it, run `.venv/Scripts/python dev.py`. It opens the app in the browser and starts it again when a Python file changes. Changes to the pages only need a refresh. The installer is only worth making when packaging could be affected, or for a release.

The first video downloads the speech model (1.6 GB, or 0.5 GB for the faster one that is offered without an Nvidia card). After that it works offline.

## Make the installer

You need [NSIS](https://nsis.sourceforge.io/) (`winget install NSIS.NSIS`).

    uv pip install -r requirements-build.txt
    .venv/Scripts/python installer/build.py

From 1.0, pushing a tag such as `v1.0.0` that matches `VERSION` in `installer/build.py` makes the installer on GitHub, in a draft release.

It brings Python and ffmpeg along. On a PC with an Nvidia card, the Shorts page offers to download the one Nvidia library that speeds up speech (0.6 GB).

## Where things are

| Path | What it does |
| --- | --- |
| `main.py` | Opens the window |
| `server.py` | The local server behind it. Only this computer can reach it |
| `jobs.py` | The queue: one long job at a time. Closing the app forgets it |
| `fetch.py`, `quiet.py` | Download a file once; run ffmpeg without a console window |
| `paths.py` | Where the user's files go: `CreatrTools` in their home folder, the folder they chose, or `CREATRTOOLS_DATA` |
| `storage.py` | Moves the user's files to a folder or drive they choose |
| `shorts/` | The Shorts tool. `engine.py` does the work, `api.py` serves the page, `downloads.py` gets the speech model, `packs/` holds what is special to a game |
| `web/` | The pages, in CreatrGrid's colours and type. `captions/` holds the caption fonts |
| `installer/` | Makes the Windows installer |

To add a tool, give it a folder with an `api.py` that has `get` and `post`, a page in `web/`, a line in `server.py`, and a link in `web/nav.js`.

Names that captions often get wrong can go in `names.txt` in the data folder.

`render-queue.txt`, if you make one, holds the path of a script that shares one computer's renders between projects.

## Test it

    .venv/Scripts/python -m unittest discover -s tests

## Rules

- Never add game files, or pictures made from them.
- Never commit a creator's photos, videos or thumbnails.

## Other people's work

Inter (SIL Open Font License, in `web/fonts`). The caption fonts, in `web/captions` with their licences: Barlow Semi Condensed, Poppins, Bebas Neue, Anton and Bangers (SIL Open Font License), and Luckiest Guy (Apache License 2.0). Only add fonts whose licence allows commercial use and shipping them in an app. The speech models are Whisper (MIT), converted for faster-whisper (MIT). The installer includes ffmpeg (GPL) as a separate program.
