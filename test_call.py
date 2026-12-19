import sys
sys.path.insert(0, '/data/data/com.termux/files/home/mesin')
from core.config import load_config
from core.dispatcher import Dispatcher

config = load_config()
d = Dispatcher(config)

print("TES 1: LLM diminta baca file via <call>")
ans = d.ask(
    messages=[{"role": "user", "content": "baca isi config.yaml dan jelaskan apa itu"}],
    system_prompt="",
    tier="default"
)
print("TES1:", repr(ans[:500]))

print("\nTES 2: LLM diminta cek RAM")
ans2 = d.ask(
    messages=[{"role": "user", "content": "berapa RAM tersedia sekarang?"}],
    system_prompt="",
    tier="default"
)
print("TES2:", repr(ans2[:500]))
