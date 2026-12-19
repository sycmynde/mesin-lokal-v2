import sys, os
os.chdir('/data/data/com.termux/files/home/mesin')
sys.path.insert(0, '/data/data/com.termux/files/home/mesin')
from core.config import load_config
from providers.local import LocalProvider
config = load_config()
lp = LocalProvider(config)
print('loaded_model:', lp.loaded_model)
print('model:', lp.model)
ans = lp.chat([{'role':'user','content':'halo'}], system_prompt='test', tier='default')
print('ANSWER:', repr(ans))
