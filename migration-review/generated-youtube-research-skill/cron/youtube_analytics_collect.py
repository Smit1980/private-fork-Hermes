from pathlib import Path
import runpy
import sys

script = Path(r"C:\Users\user\AppData\Local\HermesNext\home\profiles\researcher\skills\youtube-research-monitor\scripts\collect_youtube_transcriptapi.py")
sys.argv = [str(script), "--group", "analytics"]
runpy.run_path(str(script), run_name="__main__")
