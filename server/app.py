"""
工作站状态监测系统 - 后端服务
技术栈: FastAPI + SQLite + WebSocket

功能:
  - 接收各工作站 Agent 的状态上报 (POST /api/report)
  - 提供工作站列表查询 (GET /api/workstations)
  - WebSocket 实时推送 (/ws)
  - 自动将超时未上报的工作站标记为离线
  - 静态托管前端看板
"""

import asyncio
import json
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ----------------------------------------------------------------------------
# 配置
# ----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "workstations.db"
FRONTEND_DIR = BASE_DIR.parent / "frontend"
# 自定义别名/备注/配置覆盖文件（可选，手动维护）
OVERRIDES_PATH = BASE_DIR / "overrides.json"


def load_overrides() -> dict:
    """读取 overrides.json：{ "WS-01": {"alias": "渲染专用机", "note": "...", "cpu_model": "..."} }。
    每次调用都重新读，便于改完即时生效，无需重启服务。文件不存在或解析失败时返回空。"""
    try:
        if OVERRIDES_PATH.exists():
            with open(OVERRIDES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}

# 超过该秒数未上报，视为离线
OFFLINE_TIMEOUT = 30
# 资源占用判定忙碌的阈值(%)
BUSY_CPU_THRESHOLD = 30.0
BUSY_GPU_THRESHOLD = 30.0
# 后台离线检查间隔(秒)
OFFLINE_CHECK_INTERVAL = 5

# 预期的工作站清单（用于即使从未上报也显示出 4 个卡片）
EXPECTED_WORKSTATIONS = ["WS-01", "WS-02", "WS-03", "WS-04"]


# ----------------------------------------------------------------------------
# 数据库
# ----------------------------------------------------------------------------
def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS workstations (
            id            TEXT PRIMARY KEY,
            name          TEXT,
            os_type       TEXT,
            os_detail     TEXT,
            user          TEXT,
            login_at      REAL,
            cpu           REAL,
            gpu           REAL,
            mem           REAL,
            ip            TEXT,
            last_report   REAL,
            status        TEXT,
            cpu_model     TEXT,
            cpu_cores     INTEGER,
            gpu_model     TEXT,
            mem_total_gb  REAL,
            disk_total_gb REAL,
            disk_free_gb  REAL,
            hostname      TEXT
        )
        """
    )
    # 兼容旧库：为缺失的配置列做增量迁移
    config_columns = {
        "cpu_model": "TEXT", "cpu_cores": "INTEGER", "gpu_model": "TEXT",
        "mem_total_gb": "REAL", "disk_total_gb": "REAL", "disk_free_gb": "REAL",
        "hostname": "TEXT",
    }
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(workstations)").fetchall()}
    for col, coltype in config_columns.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE workstations ADD COLUMN {col} {coltype}")
    # 上报历史，便于后续统计使用时长趋势
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS history (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            ws_id     TEXT,
            ts        REAL,
            status    TEXT,
            user      TEXT,
            cpu       REAL,
            gpu       REAL
        )
        """
    )
    # 初始化预期工作站（占位，状态离线）
    for ws_id in EXPECTED_WORKSTATIONS:
        conn.execute(
            "INSERT OR IGNORE INTO workstations (id, name, status, last_report) VALUES (?, ?, 'offline', 0)",
            (ws_id, ws_id),
        )
    conn.commit()
    conn.close()


# ----------------------------------------------------------------------------
# 数据模型
# ----------------------------------------------------------------------------
class ReportPayload(BaseModel):
    id: str = Field(..., description="工作站唯一标识，如 WS-01")
    name: Optional[str] = Field(None, description="显示名称")
    os_type: str = Field(..., description="windows / ubuntu / linux 等")
    os_detail: Optional[str] = Field(None, description="系统详细版本")
    user: Optional[str] = Field(None, description="当前登录用户，无人登录则为空")
    login_at: Optional[float] = Field(None, description="登录时间戳(秒)")
    cpu: float = Field(0.0, description="CPU 占用率 %")
    gpu: float = Field(0.0, description="GPU 占用率 %")
    mem: float = Field(0.0, description="内存占用率 %")
    ip: Optional[str] = Field(None, description="上报机器 IP")
    # 硬件配置信息（静态，Agent 自动采集；缺省为空不覆盖已有值）
    cpu_model: Optional[str] = Field(None, description="CPU 型号")
    cpu_cores: Optional[int] = Field(None, description="CPU 逻辑核心数")
    gpu_model: Optional[str] = Field(None, description="GPU 型号")
    mem_total_gb: Optional[float] = Field(None, description="内存总量 GB")
    disk_total_gb: Optional[float] = Field(None, description="系统盘总量 GB")
    disk_free_gb: Optional[float] = Field(None, description="系统盘剩余 GB")
    hostname: Optional[str] = Field(None, description="主机名")


def compute_status(user: Optional[str], cpu: float, gpu: float) -> str:
    """忙闲判定：有人登录 + 资源高 = busy；登录但空闲 = idle；无登录 = offline。"""
    if not user:
        return "offline"
    if cpu >= BUSY_CPU_THRESHOLD or gpu >= BUSY_GPU_THRESHOLD:
        return "busy"
    return "idle"


def normalize_os(os_type: str) -> str:
    t = (os_type or "").lower()
    if "win" in t:
        return "windows"
    if "ubuntu" in t:
        return "ubuntu"
    if "linux" in t:
        return "linux"
    if "mac" in t or "darwin" in t:
        return "macos"
    return t or "unknown"


def row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    now = time.time()
    # 计算使用时长（秒）
    if d.get("login_at"):
        d["duration"] = max(0, int(now - d["login_at"]))
    else:
        d["duration"] = 0
    return d


# ----------------------------------------------------------------------------
# WebSocket 连接管理
# ----------------------------------------------------------------------------
class ConnectionManager:
    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, message: dict) -> None:
        dead = []
        text = json.dumps(message, ensure_ascii=False)
        for ws in self.active:
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


def fetch_all_workstations() -> List[dict]:
    conn = get_db()
    rows = conn.execute("SELECT * FROM workstations ORDER BY id").fetchall()
    conn.close()
    overrides = load_overrides()
    result = []
    for r in rows:
        d = row_to_dict(r)
        ov = overrides.get(d.get("id")) or {}
        if isinstance(ov, dict):
            # alias 作为显示名（优先级最高）；note 为备注
            if ov.get("alias"):
                d["display_name"] = ov["alias"]
            if ov.get("note"):
                d["note"] = ov["note"]
            # 允许手动覆盖自动采集的硬件字段
            for key in ("cpu_model", "cpu_cores", "gpu_model", "mem_total_gb",
                        "disk_total_gb", "disk_free_gb", "hostname"):
                if ov.get(key) not in (None, ""):
                    d[key] = ov[key]
        # display_name 缺省回退到 name / id
        d.setdefault("display_name", d.get("name") or d.get("id"))
        result.append(d)
    return result


async def broadcast_snapshot() -> None:
    await manager.broadcast({"type": "snapshot", "data": fetch_all_workstations()})


# ----------------------------------------------------------------------------
# 后台任务：离线检测
# ----------------------------------------------------------------------------
async def offline_watcher() -> None:
    while True:
        await asyncio.sleep(OFFLINE_CHECK_INTERVAL)
        now = time.time()
        changed = False
        conn = get_db()
        rows = conn.execute("SELECT id, last_report, status FROM workstations").fetchall()
        for r in rows:
            if r["status"] != "offline" and (now - (r["last_report"] or 0)) > OFFLINE_TIMEOUT:
                conn.execute(
                    "UPDATE workstations SET status='offline', user=NULL, login_at=NULL, cpu=0, gpu=0, mem=0 WHERE id=?",
                    (r["id"],),
                )
                changed = True
        conn.commit()
        conn.close()
        if changed:
            await broadcast_snapshot()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(offline_watcher())
    yield
    task.cancel()


# ----------------------------------------------------------------------------
# 应用
# ----------------------------------------------------------------------------
app = FastAPI(title="工作站状态监测系统", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/report")
async def report(payload: ReportPayload, request: Request):
    now = time.time()
    os_type = normalize_os(payload.os_type)
    status = compute_status(payload.user, payload.cpu, payload.gpu)
    ip = payload.ip or (request.client.host if request.client else None)
    name = payload.name or payload.id

    conn = get_db()
    # 读取旧记录，判断是否为新登录（登录时间维持稳定）
    old = conn.execute("SELECT login_at, user FROM workstations WHERE id=?", (payload.id,)).fetchone()
    login_at = payload.login_at
    if login_at is None:
        if payload.user and old and old["user"] == payload.user and old["login_at"]:
            login_at = old["login_at"]  # 同一用户持续在线，保留原登录时间
        elif payload.user:
            login_at = now  # 新登录
        else:
            login_at = None

    conn.execute(
        """
        INSERT INTO workstations (id, name, os_type, os_detail, user, login_at, cpu, gpu, mem, ip, last_report, status,
                                  cpu_model, cpu_cores, gpu_model, mem_total_gb, disk_total_gb, disk_free_gb, hostname)
        VALUES (:id,:name,:os_type,:os_detail,:user,:login_at,:cpu,:gpu,:mem,:ip,:last_report,:status,
                :cpu_model,:cpu_cores,:gpu_model,:mem_total_gb,:disk_total_gb,:disk_free_gb,:hostname)
        ON CONFLICT(id) DO UPDATE SET
            name=:name, os_type=:os_type, os_detail=:os_detail, user=:user, login_at=:login_at,
            cpu=:cpu, gpu=:gpu, mem=:mem, ip=:ip, last_report=:last_report, status=:status,
            cpu_model=COALESCE(:cpu_model, cpu_model),
            cpu_cores=COALESCE(:cpu_cores, cpu_cores),
            gpu_model=COALESCE(:gpu_model, gpu_model),
            mem_total_gb=COALESCE(:mem_total_gb, mem_total_gb),
            disk_total_gb=COALESCE(:disk_total_gb, disk_total_gb),
            disk_free_gb=COALESCE(:disk_free_gb, disk_free_gb),
            hostname=COALESCE(:hostname, hostname)
        """,
        {
            "id": payload.id, "name": name, "os_type": os_type, "os_detail": payload.os_detail,
            "user": payload.user, "login_at": login_at, "cpu": payload.cpu, "gpu": payload.gpu,
            "mem": payload.mem, "ip": ip, "last_report": now, "status": status,
            "cpu_model": payload.cpu_model, "cpu_cores": payload.cpu_cores, "gpu_model": payload.gpu_model,
            "mem_total_gb": payload.mem_total_gb, "disk_total_gb": payload.disk_total_gb,
            "disk_free_gb": payload.disk_free_gb, "hostname": payload.hostname,
        },
    )
    conn.execute(
        "INSERT INTO history (ws_id, ts, status, user, cpu, gpu) VALUES (?,?,?,?,?,?)",
        (payload.id, now, status, payload.user, payload.cpu, payload.gpu),
    )
    conn.commit()
    conn.close()

    await broadcast_snapshot()
    return {"ok": True, "status": status}


@app.get("/api/workstations")
async def list_workstations():
    return {"data": fetch_all_workstations(), "server_time": time.time()}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        # 连接即推送一次当前快照
        await ws.send_text(json.dumps({"type": "snapshot", "data": fetch_all_workstations()}, ensure_ascii=False))
        while True:
            await ws.receive_text()  # 保持连接（心跳）
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:
        manager.disconnect(ws)


@app.get("/api/health")
async def health():
    return {"ok": True, "time": time.time()}


# 静态托管前端（放在最后，避免覆盖 API 路由）
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=False)
