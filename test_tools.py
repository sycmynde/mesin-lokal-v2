import sys, os
sys.path.insert(0, '/data/data/com.termux/files/home/mesin')
os.chdir('/data/data/com.termux/files/home/mesin')

from tools.file_manager import handle_file_action
from tools.mesin_tangan import HANDS, call_tool

print("=== TOOLS TERSEDIA ===")
for name in sorted(HANDS.keys()):
    print(" -", name)

print("\n=== TEST BACA FILE (config.yaml) ===")
res = handle_file_action("read", "config.yaml")
print(res[:500])

print("\n=== TEST PANGGIL ALAT /ram ===")
res = call_tool("cek_ram", {})
print(res)

print("\n=== TEST PANGGIL ALAT /baterai ===")
res = call_tool("baterai", {})
print(res)

print("\n=== TEST LIST FOLDER ~/mesin/tools ===")
from tools.dir_manager import list_dir as _list_dir
print(_list_dir("tools"))
