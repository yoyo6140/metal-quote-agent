"""POST /api/chat:無狀態。前端每次帶整段對話,後端用 ADK Runner 跑一輪並回傳回覆、報價卡與候選。"""
import logging
import os
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from google.adk.events import Event
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..common.clock import today_tw
from ..common.config import settings
from ..common.db import get_db
from ..common.deps import current_user
from ..user.model import User
from . import tools
from .agent import root_agent
from .model import ChatUsage

log = logging.getLogger("chat")
router = APIRouter(prefix="/api/chat", tags=["chat"])

APP_NAME = "metal_quote_agent"

sessions = InMemorySessionService()
runner = Runner(app_name=APP_NAME, agent=root_agent, session_service=sessions)


class Msg(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2000)


class ChatIn(BaseModel):
    messages: list[Msg] = Field(min_length=1, max_length=40)


def _content(role: str, text: str) -> types.Content:
    return types.Content(role=role, parts=[types.Part(text=text)])


def use_quota(db: Session, user: User) -> int | None:
    """今日次數 +1 並回傳剩餘次數;超過上限回 429。上限為 0 時不限制(回傳 None)。"""
    limit = settings.chat_daily_limit
    if limit <= 0:
        return None
    stmt = insert(ChatUsage).values(user_id=user.id, day=today_tw(), count=1)
    stmt = stmt.on_conflict_do_update(index_elements=["user_id", "day"], set_={"count": ChatUsage.count + 1}).returning(ChatUsage.count)
    used = db.scalar(stmt)
    db.commit()
    if used > limit:
        raise HTTPException(429, f"今天的 AI 使用次數已達上限({limit} 次),明天再試")
    return limit - used


@router.post("")
async def chat(body: ChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not os.getenv("GOOGLE_API_KEY") and not os.getenv("GEMINI_API_KEY"):
        raise HTTPException(503, "尚未設定 GOOGLE_API_KEY,AI 助理無法使用")
    if body.messages[-1].role != "user":
        raise HTTPException(422, "最後一則必須是使用者訊息")
    remaining = use_quota(db, user)

    # 每次請求建立新的 session,把前面的對話放進去(無狀態)
    session = await sessions.create_session(app_name=APP_NAME, user_id=str(user.id), session_id=uuid.uuid4().hex,
                                            state={"user_id": user.id})
    for m in body.messages[:-1]:
        role = "user" if m.role == "user" else "model"
        await sessions.append_event(session, Event(author="user" if role == "user" else root_agent.name, content=_content(role, m.text)))

    cards: list = []
    choices: list = []
    actions: list = []
    t1, t2, t3, t4 = (tools.cards.set(cards), tools.choices.set(choices), tools.raw_input.set(body.messages[-1].text),
                      tools.actions.set(actions))
    reply = ""
    try:
        async for ev in runner.run_async(user_id=str(user.id), session_id=session.id, new_message=_content("user", body.messages[-1].text)):
            if ev.is_final_response() and ev.content and ev.content.parts:
                reply = "".join(p.text or "" for p in ev.content.parts)
    except Exception as e:  # 模型額度、網路等問題:給使用者看得懂的訊息,細節寫 log
        log.exception("chat 失敗")
        raise HTTPException(502, "AI 助理暫時無法回應,請稍後再試") from e
    finally:
        tools.cards.reset(t1), tools.choices.reset(t2), tools.raw_input.reset(t3), tools.actions.reset(t4)
    return {"reply": reply or "(沒有回覆)", "cards": cards, "choices": choices, "actions": actions, "remaining": remaining}
