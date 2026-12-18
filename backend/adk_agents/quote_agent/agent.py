import pathlib
import sys

# 讓 adk web 找得到 backend 底下的 app 套件(不必再設 PYTHONPATH)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from app.chat.agent import root_agent  # noqa: E402,F401  adk web 靠這個找到 agent(身分由 CHAT_DEBUG_USER 決定)
