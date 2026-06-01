#!/usr/bin/env python3
"""
影分身API服务 - 启动脚本
使用系统Python3（已预装numpy/faiss）
"""
import subprocess
import sys
import os

# 确保shadowclone src在路径中
api_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(api_dir, '..', 'src')

# 设置环境变量
env = os.environ.copy()
pythonpath = f"{src_dir}:{api_dir}"
if 'PYTHONPATH' in env:
    pythonpath = f"{pythonpath}:{env['PYTHONPATH']}"
env['PYTHONPATH'] = pythonpath

print(f"ShadowClone API v1.0.0")
print(f"API目录: {api_dir}")
print(f"src目录: {src_dir}")
print(f"启动命令: uvicorn app.main:app --host 0.0.0.0 --port 8000")
print("-" * 50)

# 启动uvicorn
subprocess.run(
    [
        sys.executable, "-m", "uvicorn",
        "app.main:app",
        "--host", "0.0.0.0",
        "--port", "8000",
        "--log-level", "info",
    ],
    env=env,
    cwd=api_dir,
)
