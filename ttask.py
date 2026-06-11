#!/usr/bin/env python3
"""
ttask - 团队任务同步命令行工具

使用方式:
    python ttask.py <command> [options]

也可以将 ttask.py 加入 PATH 或创建别名直接使用。
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ttask.cli import main

if __name__ == "__main__":
    sys.exit(main())
