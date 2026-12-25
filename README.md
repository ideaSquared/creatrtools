# CreatrTools

An app for creators that runs on their own computer. It turns one long video into shorts and a thumbnail.

- **Shorts** finds the best moments in a video, adds captions and makes them vertical.
- **Thumbnails** cuts the subject out of a photo, adds props and words, and puts it in a picture from the video.

It costs nothing to run. Claude can help choose clips, but only if the user turns it on and has their own key.

## Run it

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and ffmpeg (`winget install ffmpeg`).

    uv venv
    uv pip install -r requirements.txt
    .venv/Scripts/python main.py

Add `--browser` to use it in a browser, which is easier when changing the pages.

The first photo downloads the cutout model (224 MB), and the first video downloads the speech model. After that it works offline.

## Where things are

| Path | What it does |
| --- | --- |
| `main.py` | Opens the window |
| `server.py` | The local server behind it. Only this computer can reach it |
| `jobs.py` | Runs one long job at a time |
| `paths.py` | Where the user's files go: `CreatrTools` in their home folder, or `CREATRTOOLS_DATA` |
| `shorts/` | The Shorts tool. `engine.py` does the work, `api.py` serves the page, `packs/` holds what is special to a game |
| `thumbnails/` | The Thumbnails tool. `draw.py` draws both the preview and the finished picture |
| `web/` | The pages, in CreatrGrid's colours and type |

To add a tool, give it a folder with an `api.py` that has `get` and `post`, a page in `web/`, and a line each in `server.py`, `web/nav.js` and `web/home.html`.

Names that captions often get wrong can go in `names.txt` in the data folder.

`render-queue.txt`, if you make one, holds the path of a script that shares one computer's renders between projects.

## Test it

    .venv/Scripts/python -m unittest discover -s tests

## Rules

- Never add game files, or pictures made from them. The helmet, vest and rifle are our own models (`thumbnails/make_props.py`, which needs Blender).
- Never commit a creator's photos, videos or thumbnails.

## Other people's work

Inter and Anton (SIL Open Font License, in the font folders). The cutout model is BiRefNet (MIT), downloaded from the rembg project (MIT).
