#!/usr/bin/env python3
"""
工作站状态监测 - 采集 Agent (跨平台: Windows / Ubuntu / Linux)

功能:
  - 自动识别操作系统类型与版本
  - 采集当前登录用户、登录时长、CPU/GPU/内存占用
  - 定时 (默认 10 秒) 向后端上报

部署:
  1. pip install psutil requests
  2. 编辑下方 CONFIG 或通过环境变量 / 命令行参数配置 SERVER_URL 和 WS_ID
  3. python agent.py
  4. 设为开机自启 (见 README)

GPU 采集:
  - 优先调用 nvidia-smi (NVIDIA 显卡)，无则 GPU 占用记为 0
"""

import argparse
import os
import platform
import socket
import subprocess
import sys
import time

try:
    import psutil
except ImportError:
    print("缺少依赖 psutil，请执行: pip install psutil requests")
    sys.exit(1)

try:
    import requests
except ImportError:
    print("缺少依赖 requests，请执行: pip install psutil requests")
    sys.exit(1)


# ----------------------------------------------------------------------------
# 配置（可被环境变量 / 命令行参数覆盖）
# ----------------------------------------------------------------------------
CONFIG = {
    # 后端服务地址，指向局域网常开服务器
    "SERVER_URL": os.environ.get("WS_SERVER_URL", "http://127.0.0.1:8000"),
    # 本工作站唯一标识，每台机器需不同：WS-01 / WS-02 / WS-03 / WS-04
    "WS_ID": os.environ.get("WS_ID", "WS-01"),
    # 显示名称（可选）
    "WS_NAME": os.environ.get("WS_NAME", ""),
    # 上报间隔（秒）
    "INTERVAL": int(os.environ.get("WS_INTERVAL", "10")),
}


def detect_os():
    """返回 (os_type, os_detail)。"""
    system = platform.system().lower()
    if system == "windows":
        return "windows", f"Windows {platform.release()} ({platform.version()})"
    if system == "linux":
        # 区分 ubuntu 等发行版
        distro = ""
        try:
            with open("/etc/os-release", "r", encoding="utf-8") as f:
                data = {}
                for line in f:
                    if "=" in line:
                        k, v = line.strip().split("=", 1)
                        data[k] = v.strip('"')
                distro = data.get("PRETTY_NAME", "") or data.get("NAME", "")
        except Exception:
            distro = platform.release()
        os_type = "ubuntu" if "ubuntu" in distro.lower() else "linux"
        return os_type, distro or f"Linux {platform.release()}"
    if system == "darwin":
        return "macos", f"macOS {platform.mac_ver()[0]}"
    return system or "unknown", platform.platform()


def get_login_user():
    """获取当前活跃登录用户名；无人登录返回 None。

    采用 psutil.users()，过滤掉系统/服务账户。优先返回有图形会话或最近登录的用户。
    """
    try:
        users = psutil.users()
    except Exception:
        users = []
    if not users:
        return None, None

    # 过滤明显的系统账户
    ignored = {"system", "local service", "network service", ""}
    candidates = [u for u in users if (u.name or "").strip().lower() not in ignored]
    if not candidates:
        return None, None

    # 取登录时间最早的（通常是主控制台用户），登录时间作为时长基准
    candidates.sort(key=lambda u: u.started or 0)
    primary = candidates[0]
    started = primary.started if primary.started else None
    return primary.name, started


def get_gpu_usage():
    """通过 nvidia-smi 获取 GPU 利用率(%)，失败返回 0.0。"""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        vals = [float(x.strip()) for x in out.decode().splitlines() if x.strip()]
        return max(vals) if vals else 0.0
    except Exception:
        return 0.0


def get_gpu_model():
    """通过 nvidia-smi 获取 GPU 型号名称，失败返回空字符串。"""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        names = [x.strip() for x in out.decode().splitlines() if x.strip()]
        if not names:
            return ""
        # 多卡时合并显示，如 "2 x NVIDIA RTX 4090"
        if len(names) > 1 and len(set(names)) == 1:
            return f"{len(names)} x {names[0]}"
        return ", ".join(names)
    except Exception:
        return ""


def get_cpu_model():
    """获取 CPU 型号名称，跨平台尽力而为，失败返回 platform.processor()。"""
    system = platform.system().lower()
    try:
        if system == "windows":
            # 优先用 PROCESSOR_IDENTIFIER 之外的友好名称
            out = subprocess.check_output(
                ["wmic", "cpu", "get", "Name"],
                stderr=subprocess.DEVNULL, timeout=5,
            ).decode(errors="ignore")
            lines = [l.strip() for l in out.splitlines() if l.strip() and "Name" not in l]
            if lines:
                return lines[0]
        elif system == "linux":
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "model name" in line:
                        return line.split(":", 1)[1].strip()
        elif system == "darwin":
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                stderr=subprocess.DEVNULL, timeout=5,
            )
            return out.decode(errors="ignore").strip()
    except Exception:
        pass
    return platform.processor() or "未知 CPU"


def get_static_config():
    """采集相对静态的硬件配置信息（CPU 型号/核心数、内存总量、GPU 型号、主机名、磁盘）。"""
    try:
        cores = psutil.cpu_count(logical=True) or 0
    except Exception:
        cores = 0
    try:
        mem_total_gb = round(psutil.virtual_memory().total / (1024 ** 3), 1)
    except Exception:
        mem_total_gb = 0.0
    # 系统盘剩余空间
    try:
        root = "C:\\" if platform.system().lower() == "windows" else "/"
        disk = psutil.disk_usage(root)
        disk_total_gb = round(disk.total / (1024 ** 3), 1)
        disk_free_gb = round(disk.free / (1024 ** 3), 1)
    except Exception:
        disk_total_gb = disk_free_gb = 0.0
    try:
        hostname = socket.gethostname()
    except Exception:
        hostname = ""
    return {
        "cpu_model": get_cpu_model(),
        "cpu_cores": cores,
        "gpu_model": get_gpu_model(),
        "mem_total_gb": mem_total_gb,
        "disk_total_gb": disk_total_gb,
        "disk_free_gb": disk_free_gb,
        "hostname": hostname,
    }


# 静态配置只需采集一次，缓存复用（避免每次上报都调用 wmic/nvidia-smi）
_STATIC_CONFIG = None


def get_config_cached():
    global _STATIC_CONFIG
    if _STATIC_CONFIG is None:
        _STATIC_CONFIG = get_static_config()
    return _STATIC_CONFIG


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def collect():
    os_type, os_detail = detect_os()
    user, login_at = get_login_user()
    cpu = psutil.cpu_percent(interval=1)  # 1 秒采样窗口
    mem = psutil.virtual_memory().percent
    gpu = get_gpu_usage()

    payload = {
        "id": CONFIG["WS_ID"],
        "name": CONFIG["WS_NAME"] or CONFIG["WS_ID"],
        "os_type": os_type,
        "os_detail": os_detail,
        "user": user,
        "login_at": login_at,
        "cpu": round(cpu, 1),
        "gpu": round(gpu, 1),
        "mem": round(mem, 1),
        "ip": get_local_ip(),
    }
    # 附带硬件配置信息（静态，已缓存）
    payload.update(get_config_cached())
    return payload


def main():
    parser = argparse.ArgumentParser(description="工作站状态采集 Agent")
    parser.add_argument("--server", help="后端地址，如 http://192.168.1.10:8000")
    parser.add_argument("--id", help="工作站标识，如 WS-01")
    parser.add_argument("--name", help="工作站显示名称")
    parser.add_argument("--interval", type=int, help="上报间隔(秒)")
    args = parser.parse_args()

    if args.server:
        CONFIG["SERVER_URL"] = args.server
    if args.id:
        CONFIG["WS_ID"] = args.id
    if args.name:
        CONFIG["WS_NAME"] = args.name
    if args.interval:
        CONFIG["INTERVAL"] = args.interval

    report_url = CONFIG["SERVER_URL"].rstrip("/") + "/api/report"
    print(f"[Agent] 启动: id={CONFIG['WS_ID']} server={report_url} interval={CONFIG['INTERVAL']}s")

    while True:
        try:
            payload = collect()
            resp = requests.post(report_url, json=payload, timeout=10)
            status = resp.json().get("status", "?") if resp.ok else f"HTTP {resp.status_code}"
            print(f"[{time.strftime('%H:%M:%S')}] 上报成功 user={payload['user']} "
                  f"cpu={payload['cpu']}% gpu={payload['gpu']}% -> {status}")
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] 上报失败: {e}")
        time.sleep(max(2, CONFIG["INTERVAL"]))


if __name__ == "__main__":
    main()
