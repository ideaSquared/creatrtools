"""Run another program, such as ffmpeg, without a console window flashing up over the app."""
import functools, subprocess

run = functools.partial(subprocess.run, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
