"""Run from RL_rubrics with uv run --with playwright python -X utf8 run_p0.py."""
import subprocess
import sys
from pathlib import Path


def main():
    root=Path(__file__).resolve().parent
    for stage in ['market','browser','check','indicators','agent','feedback','review','publish']:
        subprocess.run([sys.executable,'-X','utf8','p0_'+stage+'.py'],check=True,cwd=root)
    subprocess.run([sys.executable,'-X','utf8','-m','unittest','test_p0'],check=True,cwd=root)


if __name__=='__main__':
    main()
