import sys, os
sys.path.insert(0, '/data/data/com.termux/files/home/mesin')
from core.config import load_config
from core.dispatcher import Dispatcher

config = load_config()
d = Dispatcher(config)
print('local_available:', d.local_available())
print('local.loaded_model:', d.local.loaded_model)

ans = d.ask(
    messages=[{'role': 'user', 'content': 'halo'}],
    system_prompt='test',
    tier='default'
)
print('ANSWER:', repr(ans))
