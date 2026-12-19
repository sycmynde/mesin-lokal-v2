import sys, os
sys.path.insert(0, '/data/data/com.termux/files/home/mesin')
from core.config import load_config
from core.dispatcher import Dispatcher
from core.session import Session
from core.context_manager import ContextManager
from core.memory import Memory

config = load_config()
d = Dispatcher(config)
session = Session()
memory = Memory()
cm = ContextManager(memory)

session.add("user", "halo")
msgs = session.get_messages()[-6:]
print("MSGS:", msgs)

sp = cm.build("normal", "", "", "", "halo")
print("SYSTEM_PROMPT:", repr(sp[:200]))

ans = d.ask(messages=msgs, system_prompt=sp, tier="default")
print("ANSWER:", repr(ans))
