# CreatrTools

An app for creators that writes the subtitles of a video, on their own computer. Choose a video, and it puts an `.srt` file beside it, to bring into Premiere Pro, Final Cut Pro or DaVinci Resolve.

- The subtitles are a few words at a time, without full stops and commas. English only.
- Swear words get stars in them, unless you turn that off. The sound of the video is not changed.
- An `.srt` holds only words and times. You choose the font and colours in your editor.
- The app has the steps to import it in each editor.
- The times are those of the video you chose, so choose the finished edit, or the recording before you start to edit it.

It costs nothing to run. The first video downloads the speech model (1.6 GB, or 0.5 GB for the faster one that is offered without an Nvidia card). After that it works offline.

It runs on Windows, and on Macs with an Apple chip (M1 or later) and macOS 14 or later.

## Run it

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and ffmpeg (`winget install ffmpeg`, or `brew install ffmpeg` on a Mac). On a Mac, write `.venv/bin/python` where it says `.venv/Scripts/python`.

    uv venv
    uv pip install -r requirements.txt
    .venv/Scripts/python main.py

Add `--browser` to use it in a browser.

To work on it, run `.venv/Scripts/python dev.py`. It opens the app in the browser and starts it again when a Python file changes. Changes to the page only need a refresh. The installer is only worth making when packaging could be affected, or for a release.

## Make the installer

You need [NSIS](https://nsis.sourceforge.io/) (`winget install NSIS.NSIS`).

    uv pip install -r requirements-build.txt
    .venv/Scripts/python installer/build.py

From 1.0, pushing a tag such as `v1.0.0` that matches `VERSION` in `installer/build.py` makes the installer on GitHub, in a draft release.

It brings Python and ffmpeg along. On a PC with an Nvidia card, the app offers to download the one Nvidia library that speeds up speech (0.6 GB).

## Make the Mac app

Start the Mac workflow by hand on GitHub's Actions page. It builds the app on one of GitHub's Macs, opens it there, subtitles a short clip, and keeps the `.dmg` for 3 days, with pictures of the screen. A Mac's minutes cost about ten times as much as others, so it never runs by itself.

On your own Mac: `uv pip install -r requirements-build.txt`, then `.venv/bin/python installer/build_mac.py`.

It is not signed with an Apple developer account, so a Mac blocks it the first time. To open it:

1. Open the `.dmg`, and drag CreatrTools to Applications.
2. Open CreatrTools. When the Mac says that it could not check it, choose Done.
3. Go to System Settings > Privacy & Security, scroll down, and choose Open Anyway beside CreatrTools.

The Mac can also ask whether CreatrTools may use the Desktop, Documents or Downloads folder. It needs that to save the subtitles beside the video.

## Where things are

| Path | What it does |
| --- | --- |
| `main.py` | Opens the window |
| `server.py` | The local server behind it. Only this computer can reach it |
| `subtitles.py` | Listens to a video and writes its `.srt` |
| `downloads.py` | Gets the speech model, and Nvidia's library |
| `jobs.py` | The queue: one video at a time. Closing the app forgets it |
| `explorer.py` | Shows a finished file in its folder, on Windows |
| `fetch.py`, `quiet.py` | Download a file once; run ffmpeg without a console window |
| `paths.py` | Where the downloads go: `CreatrTools` in the user's home folder (in `Library/Application Support` on a Mac), the folder they chose in the installer, or `CREATRTOOLS_DATA` |
| `web/` | The page, in CreatrGrid's colours and type |
| `installer/` | Makes the Windows installer (`build.py`) and the Mac app (`build_mac.py`), and tries the Mac app (`try_mac.py`) |

Names that it often gets wrong can go in `names.txt` in the downloads folder.

## Test it

    .venv/Scripts/python -m unittest discover -s tests

## Rules

- Never commit a creator's videos, or subtitles made from them.

## Other people's work

Inter (SIL Open Font License, in `web/fonts`). The speech models are Whisper (MIT), converted for faster-whisper (MIT). The installer includes ffmpeg (GPL; LGPL in the Mac app) as a separate program.
