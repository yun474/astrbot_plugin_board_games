import sys
from pathlib import Path

# 让测试可以直接 import core.*（core 下的纯逻辑模块不依赖 AstrBot）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
