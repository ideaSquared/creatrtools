"""What the app downloads once: the speech model, and Nvidia's library if the user wants their graphics card used."""
import ctypes, glob, os, sys, zipfile

import paths
from fetch import fetch

# where it comes from (pinned to one version), its small files, and the SHA-256 of model.bin
BEST = ('dropbox-dash/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf',
        ('config.json', 'preprocessor_config.json', 'tokenizer.json', 'vocabulary.json'), 'e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da')
FASTER = ('Systran/faster-whisper-small.en/resolve/d1d751a5f8271d482d14ca55d9e2deeebbae577f',
          ('config.json', 'tokenizer.json', 'vocabulary.txt'), '62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a')
NVIDIA = paths.MODELS / 'nvidia'
CUBLAS = ('https://files.pythonhosted.org/packages/20/e2/fc9a0e985249d873150276d5afb02e39a66817fedbf1a385724393e505ed/'
          'nvidia_cublas_cu12-12.9.2.10-py3-none-win_amd64.whl', '623f43027d40d44ceadf0043f002bd25cf353e8f13ce90b9a87057019f560661')


def speech(faster, say):
    """The folder of the speech model."""
    source, small, check = FASTER if faster else BEST
    folder = paths.MODELS / ('speech-faster' if faster else 'speech-best')
    for f in small:
        fetch(f'https://huggingface.co/{source}/{f}', folder / f, lambda text: None, 'the speech model')
    fetch(f'https://huggingface.co/{source}/model.bin', folder / 'model.bin', say, 'the speech model', check)
    return folder


def card():
    """Whether this computer has an Nvidia card, which its driver shows."""
    try:
        return bool(ctypes.WinDLL('nvcuda.dll'))
    except (OSError, AttributeError):
        return False


def nvidia_folders():
    """Where Nvidia's library is: downloaded by the app, or put in the venv by pip."""
    return [d for d in (str(NVIDIA), *glob.glob(sys.prefix + '/Lib/site-packages/nvidia/*/bin')) if glob.glob(d + '/cublas64_*.dll')]


def nvidia(say):
    """Get the one Nvidia library that speech needs, out of the package Nvidia publishes for Python."""
    package = NVIDIA / 'cublas.whl'
    fetch(CUBLAS[0], package, say, "Nvidia's library", CUBLAS[1])
    say('Unpacking')
    with zipfile.ZipFile(package) as z:
        inside = {n.rsplit('/', 1)[-1]: n for n in z.namelist()}
        for name in ('License.txt', 'cublasLt64_12.dll', 'cublas64_12.dll'):        # the last one is what nvidia_folders looks for
            part = NVIDIA / (name + '.part')
            with z.open(inside[name]) as source, part.open('wb') as f:
                while block := source.read(1 << 20):
                    f.write(block)
            os.replace(part, NVIDIA / name)
    package.unlink()
