"""Run another program, such as ffmpeg, or only start it, without a console window flashing up over the app."""
import functools, subprocess

run, start = (functools.partial(f, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) for f in (subprocess.run, subprocess.Popen))
