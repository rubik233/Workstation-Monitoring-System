# 工作站状态监测系统

实时监测团队 4 台公共工作站的运行状态，提供科技感深色看板，可在浏览器访问，也可嵌入飞书作为应用使用。

---

## 一、能看到什么

看板以卡片形式实时展示每台工作站：

| 信息 | 说明 |
|------|------|
| 当前系统 | Windows / Ubuntu / Linux（带版本与图标颜色区分） |
| 使用人 | 当前登录的用户名 |
| 使用时长 | 自该用户登录至今的时长 |
| 忙碌 / 空闲 / 离线 | 状态徽标，颜色区分（红=忙碌、青=空闲、灰=离线） |
| CPU / GPU / 内存 | 实时占用率进度条 |

顶部汇总忙碌 / 空闲 / 离线台数、实时连接状态、当前时钟。
数据通过 **WebSocket 实时推送**，无需手动刷新。

---

## 二、系统架构

```
 ┌─────────────┐   每10秒上报    ┌──────────────────────┐
 │  工作站 1-4  │  ────────────▶ │   后端服务 (FastAPI)   │
 │  采集 Agent  │   HTTP POST    │   - 接收上报           │
 │ (Win/Ubuntu)│                │   - SQLite 存储        │
 └─────────────┘                │   - WebSocket 推送     │
                                │   - 托管前端看板       │
                                └──────────┬───────────┘
                                           │ WebSocket 实时
                                           ▼
                                ┌──────────────────────┐
                                │  看板 (浏览器/飞书)    │
                                └──────────────────────┘
```

- **采集 Agent**：部署在每台工作站，采集系统/用户/资源并定时上报。
- **后端服务**：部署在局域网一台常开机器（已选方案）。
- **看板前端**：浏览器或飞书内访问 `http://服务器IP:8000`。

忙闲判定（已选"两者结合"）：
- 有人登录 **且** CPU≥30% 或 GPU≥30% → **忙碌**
- 有人登录但资源占用低 → **在线空闲**
- 无人登录 / 超过 30 秒未上报 → **离线**

> 可在 `server/app.py` 顶部调整阈值 `BUSY_CPU_THRESHOLD`、`BUSY_GPU_THRESHOLD`、`OFFLINE_TIMEOUT`。

---

## 三、部署步骤

### 第 1 步：启动后端服务（在一台常开的局域网机器上）

需要 Python 3.8+。

**Windows：** 双击 `start_server.bat`
**Linux：** `bash start_server.sh`

启动后记下这台机器的局域网 IP（如 `10.30.60.212`）。
打开浏览器访问 `http://10.30.60.212:8000` 即可看到看板（初始 4 台均为离线，待 Agent 上报后变化）。

#### 1.1 放行 8000 端口（必做）

工作站 Agent 需要通过 8000 端口连到后端，必须在后端主机上放行该端口的**入站**流量，否则看板始终显示离线。

**Windows（管理员 PowerShell 执行一次即可）：**
```powershell
New-NetFirewallRule -DisplayName "WorkstationMonitor-8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
```
> 也可在「Windows Defender 防火墙 → 高级设置 → 入站规则 → 新建规则 → 端口 → TCP 8000 → 允许连接」手动添加。

**Ubuntu（如启用了 ufw）：**
```bash
sudo ufw allow 8000/tcp
sudo ufw reload
```

放行后，可在任意一台工作站浏览器访问 `http://10.30.60.212:8000` 验证是否能打开看板。

#### 1.2 设置开机自启（推荐）

让后端服务在主机重启后自动运行，无需手动启动。

**Windows（任务计划程序）：**
1. 用 UTF8-BOM 编码的 `server/run_server.ps1` 作为启动脚本（已随项目提供）。
2. 通过任务计划程序注册一个登录时触发的任务（项目内 `server/TaskScheduler_AutoStart.xml` 为现成模板）：
   ```powershell
   schtasks /Create /TN "WorkstationMonitorServer" /XML "server\TaskScheduler_AutoStart.xml" /F
   ```
3. 验证：重启或注销后重新登录，浏览器访问 `http://10.30.60.212:8000` 应能直接打开。
4. 取消自启：`schtasks /Delete /TN "WorkstationMonitorServer" /F`

> 说明：因路径含中文，脚本须为 UTF8-BOM、任务 XML 须为 UTF-16 编码，否则会出现乱码导致启动失败。项目内提供的模板已处理好编码。

**Ubuntu（systemd）：** 创建 `/etc/systemd/system/ws-monitor-server.service`：
```ini
[Unit]
Description=Workstation Monitor Backend
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/ws-monitor/server
ExecStart=/usr/bin/python3 /opt/ws-monitor/server/app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
然后：`sudo systemctl enable --now ws-monitor-server`


### 第 2 步：在每台工作站部署采集 Agent

把 `agent` 文件夹拷到每台工作站，需要 Python 3.8+。

#### 方式 A：后台运行 + 开机自启（推荐）

**Windows**：
1. 打开 `agent/dist/` 目录，找到对应编号的安装脚本：
   - 第 1 台机器双击 `WS-01_install_background.bat`
   - 第 2 台机器双击 `WS-02_install_background.bat`
   - 第 3 台机器双击 `WS-03_install_background.bat`
   - 第 4 台机器双击 `WS-04_install_background.bat`

2. 脚本会自动完成：
   - 检测 Python 并安装依赖
   - 以无窗口方式后台启动 Agent
   - 设置开机自动运行

完成后效果：
- ✅ **关闭终端窗口不会停止上报**
- ✅ **每次开机/登录自动启动**
- ✅ **不需要管理员权限**

停止/卸载：双击 `uninstall_agent.bat`，输入对应 ID（如 `WS-01`）。

**Ubuntu**：
1. 打开 `agent/dist/` 目录，运行对应编号的安装脚本：
   ```bash
   bash WS-01_install_background.sh  # 第 1 台
   bash WS-02_install_background.sh  # 第 2 台
   # ...以此类推
   ```

2. 脚本会自动配置 systemd 用户服务，实现后台运行和开机自启。

停止/卸载：`bash uninstall_agent.sh`

> **重要**：每台机器的脚本已预配对应的 ID（WS-01～04）和服务器地址 `http://10.30.60.212:8000`，**无需手动编辑**。如需更改服务器地址，在脚本顶部修改 `SERVER=` 这行。

#### 方式 B：前台运行（仅测试用）

如果只是临时测试，可以用前台脚本：

- **Windows：** 双击 `agent/dist/WS-01_start.bat`（会弹黑窗口，关窗口即停止）
- **Ubuntu：** `bash agent/dist/WS-01_start.sh`

也可直接命令行运行：
```bash
python agent.py --server http://10.30.60.212:8000 --id WS-01 --name "渲染机A"
```

Agent 会每 10 秒上报一次，看板随即显示该工作站状态。

---

## 四、接入飞书（作为应用使用）

系统看板是标准网页，可作为「网页应用」嵌入飞书工作台，团队成员在飞书内点开即用。

> 前提：后端地址需对飞书可访问。局域网部署时，需保证打开飞书的设备与服务器在同一网络；若要在外网/手机端访问，需将后端发布到有公网域名（HTTPS）的地址。

操作步骤：

1. 进入 **飞书开发者后台**（https://open.feishu.cn） → 创建「企业自建应用」。
2. 左侧菜单 **添加应用能力** → 选择 **网页应用 / 工作台小组件**。
3. 在「网页」配置中，将 **桌面端主页 / 移动端主页** 的 URL 填为看板地址：
   `http://192.168.1.10:8000`（或你的公网 HTTPS 地址）。
4. 在 **权限管理** 中按需开通可见范围，**版本管理与发布** 提交发布给团队。
5. 发布后，团队成员在飞书「工作台」即可看到该应用图标，点击直接打开看板。

> 提示：飞书移动端要求 HTTPS。若仅在公司内网 PC 上使用，桌面端 HTTP 即可；如需手机端，请为后端配置 HTTPS（如用 Nginx 反向代理 + 证书，或内网穿透服务）。

---

## 五、更换后端主机

当需要把后端服务迁移到另一台机器时，**无需修改任何后端代码**，按以下步骤操作即可。

> 示例：从旧主机迁移到新主机 `10.30.60.212`。以下命令/地址中的 IP 请替换为你的新主机实际局域网 IP。

### 第 1 步：在新主机上部署后端

1. 把 `server/` 文件夹拷贝到新主机。
   - 想**保留历史数据**：连同 `server/workstations.db` 一起拷过去。
   - **不需要历史数据**：只拷代码，首次启动会自动新建空数据库。
2. 确认新主机已安装 Python 3.8+。
3. 启动服务：Windows 双击 `start_server.bat`；Ubuntu 执行 `bash start_server.sh`。
4. 记下新主机的局域网 IP（如 `10.30.60.212`）。

### 第 2 步：放行端口 + 设置开机自启

参照「第 1 步 → 1.1 放行 8000 端口」和「1.2 设置开机自启」在**新主机**上各执行一次。
（注意：旧主机上的防火墙规则和开机自启任务不会自动迁移，必须在新主机重新设置。）

### 第 3 步：更新各 Agent 的服务器地址

`agent/dist/` 下的各脚本里写死了后端地址，需要全部指向新主机。每个脚本顶部这一行：
```
set "SERVER=http://旧IP:8000"     ← Windows (.bat)
SERVER="http://旧IP:8000"          ← Ubuntu (.sh)
```
改成新主机地址（如 `http://10.30.60.212:8000`）。涉及 `agent/dist/` 下 8 个脚本（WS-01~04 的 `.bat` 与 `.sh`）。

### 第 4 步：在各工作站重新部署 Agent

每台工作站上：
1. 先运行 `uninstall_agent.bat`（Windows）/ `uninstall_agent.sh`（Ubuntu）停掉指向旧主机的后台进程，避免重复进程。
2. 再双击 / 运行对应的 `WS-0X_install_background.*`，新的后台 Agent 即指向新主机。

### 第 5 步：停用旧主机服务

在旧主机上停止后端并取消其开机自启，避免两台同时运行：
- Windows：`schtasks /Delete /TN "WorkstationMonitorServer" /F`，并结束正在运行的 Python 进程。
- Ubuntu：`sudo systemctl disable --now ws-monitor-server`。

### 验证

打开 `http://10.30.60.212:8000`，确认 4 台工作站陆续上报、状态正常刷新即迁移完成。

---

## 六、卡片配置信息展示与自定义

每个工作站卡片底部会显示「配置信息」区块：**CPU 型号与核心数、显卡型号、内存总量、主机名、磁盘容量**。这些信息无需任何手动操作——Agent 会在首次启动时自动采集并随心跳上报，看板自动展示。

> 重要：以下所有自定义都**不需要改动脚本里的工作站 ID（如 `WS-01`）**。ID 由 Agent 的 `--id` 参数决定，是工作站的唯一标识；显示名称、备注、硬件信息都是独立的展示字段，互不影响。

### 1. 配置信息从哪来（默认行为）

Agent 自动采集，跨平台均可：

| 字段 | 采集方式 |
|------|----------|
| CPU 型号 | Windows `wmic` / Linux `/proc/cpuinfo` / macOS `sysctl` |
| CPU 核心数、内存、磁盘 | `psutil` |
| 显卡型号 | `nvidia-smi`（非 N 卡则留空，不影响其他字段） |
| 主机名 | 系统主机名 |

硬件信息只采集一次并缓存，不会反复调用，几乎无额外开销。

### 2. 自定义显示名称 / 备注 / 手动覆盖硬件（可选）

如果想给卡片起一个更友好的名字（例如把 `WS-01` 显示为「渲染专用机」）、加一行备注，或在采集不准时手动指定硬件型号，可使用 **`overrides.json`**，全程不碰脚本与 ID。

**操作步骤：**

1. 进入 `server/` 目录，复制模板：把 `overrides.example.json` 复制为 `overrides.json`。
2. 用记事本编辑 `overrides.json`，键为工作站 ID（与 Agent `--id` 一致），按需填写字段：

   ```json
   {
     "WS-01": { "alias": "渲染专用机", "note": "三楼A区·谨慎重启" },
     "WS-02": { "alias": "建模工作站", "gpu_model": "NVIDIA RTX 4090" }
   }
   ```

3. 保存即生效——后端每次请求都会重新读取该文件，**无需重启服务，刷新看板即可看到**。

**可填字段：**

| 字段 | 作用 |
|------|------|
| `alias` | 卡片显示名称，优先级高于默认的 ID（不改变 ID 本身） |
| `note` | 备注，显示在配置区底部 |
| `cpu_model` / `gpu_model` / `mem_total_gb` / `cpu_cores` / `disk_total_gb` / `disk_free_gb` / `hostname` | 手动覆盖对应硬件字段，未填的字段仍用 Agent 自动采集值 |

> 说明：`overrides.json` 完全可选。不创建该文件时，卡片显示 ID 作为名称、硬件全部用自动采集值。删除该文件即全部回退默认。只填写部分字段时，其余字段不受影响。

---

## 七、目录结构

```
工作站状态监测/
├── server/                后端服务
│   ├── app.py             FastAPI 主程序
│   ├── requirements.txt   后端依赖
│   ├── overrides.example.json  别名/备注/硬件覆盖模板(可复制为 overrides.json)
│   └── workstations.db    SQLite 数据库(自动生成)
├── agent/                 采集 Agent (部署到每台工作站)
│   ├── agent.py           采集脚本
│   ├── requirements.txt   Agent 依赖
│   └── dist/              各工作站专用脚本(已预配 ID 和服务器地址)
│       ├── WS-0X_install_background.bat/.sh  后台运行+开机自启(推荐)
│       ├── WS-0X_start.bat/.sh               前台运行(仅测试)
│       ├── install_background.ps1            Windows 后台安装辅助脚本
│       ├── uninstall_agent.bat               Windows 停止/卸载
│       └── uninstall_agent.sh                Ubuntu 停止/卸载
├── frontend/              看板前端
│   ├── index.html
│   ├── style.css
│   └── app.js
├── start_server.bat       服务端启动 (Windows)
├── start_server.sh        服务端启动 (Linux)
└── README.md              本文档
```

---

## 八、常见问题

**Q：想给工作站起别名或加备注，需要改脚本吗？**
A：不需要。在 `server/` 下把 `overrides.example.json` 复制为 `overrides.json`，按 ID 填写 `alias`/`note` 即可，保存即生效，无需重启。详见「六、卡片配置信息展示与自定义」。工作站 ID（`--id`）始终不变。

**Q：看板一直显示离线？**
A：确认对应工作站的 Agent 已运行且 `--server` 地址正确；检查服务器 8000 端口防火墙；Agent 日志会打印「上报成功/失败」。

**Q：关掉终端窗口后就无法上报了？**
A：请使用「方式 A：后台运行」部署 Agent（双击 `WS-0X_install_background.bat`）。方式 B 的前台脚本仅用于临时测试，关窗口即停止。

**Q：后台 Agent 如何停止？**
A：Windows 双击 `uninstall_agent.bat` 并输入 ID；Ubuntu 运行 `bash uninstall_agent.sh`。这会移除开机自启并停止后台进程。

**Q：GPU 占用一直是 0？**
A：GPU 采集依赖 NVIDIA 的 `nvidia-smi`。非 N 卡或未安装驱动时 GPU 记为 0，不影响其他功能。忙闲判定此时主要看 CPU。

**Q：使用人显示为系统账户？**
A：Agent 已过滤常见系统账户，取登录时间最早的活跃用户作为主使用人。如需定制可改 `agent.py` 的 `get_login_user()`。

**Q：想增减工作站数量？**
A：修改 `server/app.py` 顶部 `EXPECTED_WORKSTATIONS` 列表，并相应配置各 Agent 的 `--id`。
