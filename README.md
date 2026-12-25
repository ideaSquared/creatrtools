# CreatrTools

An app for creators that runs on their own computer. It turns one long video into shorts and a thumbnail.

- **Videos** takes your finished videos, puts them in a queue, and gives back each whole video with subtitles (`long.mp4`, and `long.srt` to upload beside the original) and vertical shorts from it: the moments it recommends, and any part you drag across. You look first, and only what you tick is rendered. Swearing is bleeped and masked unless you turn that off. To check the subtitles, go from one unsure word to the next with Enter; a word you fix can be changed everywhere, and in every later video.
- **Thumbnails** cuts the subject out of a photo, adds props and words, and puts it in a picture from the video.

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

The first photo downloads the cutout model (224 MB), and the first video downloads the speech model (1.6 GB, or 0.5 GB for the faster one that is offered without an Nvidia card). After that it works offline.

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
| `thumbnails/` | The Thumbnails tool. `draw.py` draws both the preview and the finished picture |
| `web/` | The pages, in CreatrGrid's colours and type |
| `installer/` | Makes the Windows installer |

To add a tool, give it a folder with an `api.py` that has `get` and `post`, a page in `web/`, and a line each in `server.py`, `web/nav.js` and `web/home.html`.

Names that captions often get wrong can go in `names.txt` in the data folder.

`render-queue.txt`, if you make one, holds the path of a script that shares one computer's renders between projects.

## Test it

    .venv/Scripts/python -m unittest discover -s tests

## Rules

- Never add game files, or pictures made from them. The helmet, vest and rifle are our own models (`thumbnails/make_props.py`, which needs Blender).
- Never commit a creator's photos, videos or thumbnails.

## Other people's work

Inter and Anton (SIL Open Font License, in the font folders). The cutout model is BiRefNet (MIT), downloaded from the rembg project (MIT). The speech models are Whisper (MIT), converted for faster-whisper (MIT). The installer includes ffmpeg (GPL) as a separate program.
