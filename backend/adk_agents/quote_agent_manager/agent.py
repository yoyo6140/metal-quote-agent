import pathlib
import sys

# 讓 adk web 找得到 backend 底下的 app 套件(不必再設 PYTHONPATH)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from app.chat.agent import debug_agent  # noqa: E402

root_agent = debug_agent("manager")
