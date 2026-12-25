# CLAUDE.md

CreatrTools writes the subtitles of a video on the creator's own computer, for Windows and Macs with an Apple chip. Read
`README.md` first: it lists what each file does.

## Commands

- Test: `.venv/Scripts/python -m unittest discover -s tests` (`.venv/bin/python` on a Mac). Nothing runs the tests on a pull
  request, so run them yourself.
- Work on it: `.venv/Scripts/python dev.py` opens the app in the browser and restarts it when a Python file changes.

## Working here

- Videos never leave the computer. The only downloads are the speech model and Nvidia's library, and `server.py` answers only this
  computer. Keep it that way: it is what the app promises.
- The version is `VERSION` in `installer/build.py`. Pushing a matching tag from v1.0.0 up builds the installer into a draft
  release. Merging to `main` publishes nothing.
- The Mac workflow costs about ten times as much as others, so start it only when asked. Say in the pull request when a change
  that could affect the Mac has not been tried on one.
- Build the installer only when packaging could be affected.
- Never commit a creator's videos, or subtitles made from them. This repo is public.
- New fonts, models or programs need a licence that allows us to ship them, and a line under "Other people's work" in `README.md`.
