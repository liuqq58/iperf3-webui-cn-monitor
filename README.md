# iPerf3 WebUI 汉化增强版 · 局域网测速 + 持续监测

在 NAS 上用 Docker 部署一个网页版 iperf3 测试台：**快速测速** + **长时间稳定性持续监测**，全中文界面，浏览器即用。

基于开源项目 [MaddyDev-glitch/iperf3-webui](https://github.com/MaddyDev-glitch/iperf3-webui)（MIT 许可）汉化修改，新增持续监测、稳定性评估、本机 IP 显示、终端套件下载、连接预检等能力。

---

## ✨ 功能

| 功能 | 说明 |
| :--- | :--- |
| ⚡ 快速测速 | TCP/UDP、发送/接收、1–16 并发流，仪表盘 + 实时输出（上游功能汉化） |
| 📈 持续监测（新增） | 时长 1 分钟 ~ 24 小时，采样间隔 1–60 秒，实时速度折线图 |
| 📊 实时统计 | 当前 / 平均 / 最低 / 最高速率；TCP 重传数；UDP 抖动与丢包率（结束时结算） |
| ✅ 稳定性评估（新增） | 测试结束按波动系数 (CV) 自动分级：非常稳定 / 稳定 / 轻微波动 / 明显波动，UDP 结合丢包率判定 |
| 🖥️ 本机 IP 显示 | 自动识别访问页面的电脑 IP，一键填入目标地址 |
| 💻 终端套件下载 | 页面内置 Windows 套件（iperf3.exe + 编号脚本 + 中文说明），局域网高速下载 |
| 🛡️ 连接预检 | 启动前 3 秒内探测目标端口，不通立即弹出明确错误提示，不再干等 |
| 🔧 引擎可替换 | `IPERF3_BIN` 环境变量指定任意 iperf3 二进制，已验证 3.12 与 3.22.1 |
| 🔄 断线恢复 | 刷新页面自动接回正在运行的监测；随时可停止 |

## 📷 界面截图

| 快速测速 | 持续监测参数 |
| :---: | :---: |
| ![快速测速](docs/screenshots/01-quick-test.png) | ![监测参数](docs/screenshots/02-monitor-form.png) |

| 监测进行中（实时曲线） | UDP 结束结算 + 稳定性评估 |
| :---: | :---: |
| ![监测进行中](docs/screenshots/03-monitor-running.png) | ![UDP 评估](docs/screenshots/04-udp-verdict.png) |

## 🧭 架构：测的是哪条链路（必读）

网页控制的 iperf3 **客户端运行在 NAS 容器里**，流量路径是 `NAS ↔ 目标 IP`：

```
浏览器(任意电脑) ──HTTP──> NAS 容器(Flask + iperf3 客户端)
                              │
                              │  iperf3 TCP/UDP 流量
                              ▼
                        目标 IP 的 iperf3 服务端
```

- 目标填 **NAS 自己** → 测的是 NAS 内部回环，**不经过任何电脑网卡**（可用来验证服务本身）。
- 要测**某台电脑的网卡**：在那台电脑上运行 `iperf3 -s`（Windows 用页面下载的套件，双击脚本即可），网页目标填**那台电脑的 IP**。
- 「NAS 发送」= 目标网卡收包方向；「NAS 接收」= 目标网卡发包方向。两个方向都测更全面。

## 🚀 快速开始

### NAS / 服务器端（Docker）

```bash
git clone https://github.com/<你的用户名>/iperf3-webui-cn-monitor.git
cd iperf3-webui-cn-monitor
docker compose up -d --build
```

打开 `http://NAS_IP:8520` 即可。

> **推荐 host 网络**（compose 默认）：bridge 网络下容器 → 宿主机 UDP 5201 可能不通（网卡 checksum offload 问题），TCP 不受影响。
> 端口改法：编辑 `docker-compose.yml` 的 `PORT`。不用 host 网络时改为 `ports: ["8520:5000"]`。

不使用 compose 时：

```bash
docker build -t iperf3-webui-cn .
docker run -d --name iperf3-webui --restart unless-stopped \
  --network host -e PORT=8520 iperf3-webui-cn
```

### Windows 终端（被测电脑）

1. 打开网页顶部「💻 终端电脑准备」卡片，下载**完整套件** zip；
2. 解压到任意目录（所有文件已在一起，无需移动）；
3. 双击 `1-firewall-allow.bat` 放行防火墙（管理员确认点「是」，只需一次）；
4. 双击 `2-start-server.bat`，看到 `Server listening on 5201` 即就绪，**窗口保持打开**；
5. 回网页：本机 IP 点「填入目标」→ 选协议/方向/时长 → 开始。

套件重建/升级 Windows iperf3 版本：`python3 scripts/build-kit.py`（从 GitHub 下载官方构建重新打包，详见脚本内说明）。

## 🔀 iperf3 版本兼容性

网页通过**解析 iperf3 文本输出**工作，因此对输出版本格式敏感。已实测验证：

| 组合 | TCP | UDP | 结果 |
| :--- | :---: | :---: | :--- |
| 3.12 客户端 ↔ 3.12 服务端 | ✅ | ✅ | 正常 |
| 3.22.1 客户端 ↔ 3.22.1 服务端 | ✅ | ✅ | 正常 |
| 3.22.1 客户端 ↔ 3.12 服务端（双向） | ✅ | ✅ | 正常 |
| 3.12 客户端 ↔ 3.22.1 服务端 | ✅ | ✅ | 正常 |

3.12 → 3.22.1 的区间行、`[SUM]` 行、结束 `sender/receiver` 结算行格式完全一致，解析器无需改动。

### 指定 / 升级 iperf3 引擎

镜像默认用发行版自带 iperf3。想用其他版本（如静态编译的最新版）：

1. 下载静态二进制（推荐 [userdocs/iperf3-static](https://github.com/userdocs/iperf3-static/releases)，免依赖）；
2. 挂载进容器并设置环境变量：

```yaml
environment:
  - IPERF3_BIN=/opt/iperf3/iperf3-3.22.1
volumes:
  - ./bin:/opt/iperf3:ro
```

页面顶部会显示实际使用的引擎版本，便于确认。

## 🔧 维护指南：未来 iperf3 升级后页面异常怎么办

**症状**：点开始后 iperf3 实际在跑，但网页速度为 0 / 曲线不动 / 统计缺失。
**原因**：新版 iperf3 改了文本输出格式，正则解析失配。

**修复位置全部在 `app.py`**（按下表对号入座）：

| 位置 | 作用 | 失配症状 |
| :--- | :--- | :--- |
| `bandwidth_pattern`（文件顶部全局正则） | 快速测速 SSE 提取速率 | 快速测速仪表盘不动 |
| `convert_bandwidth()` | 速率单位换算（K/M/G/bps） | 速度显示 0 |
| `stream_iperf()` | 快速测速 SSE；`iperf Done` 结束标记 | 快速测速不结束 |
| `_parse_monitor_line()` | 监测区间行：时间 / 速率 / TCP retr / UDP 数据报数 | 监测曲线不出点 |
| `_parse_final_line()` | 结束 `sender/receiver` 结算行：抖动 / 丢包 | UDP 结束无抖动丢包 |

**诊断方法**：在 NAS 上手动跑一遍，对照输出改上述正则：

```bash
iperf3 -c <目标IP> -p 5201 -t 5 -i 1 --forceflush          # TCP 区间行 + retr
iperf3 -c <目标IP> -p 5201 -t 5 -i 1 --forceflush -u -b 100M  # UDP 区间行 + 结束结算行
```

重点核对：速率单位后缀（`K/M/G bits/sec`，新版可能出裸 `bits/sec`，本仓库正则已兼容）、多流 `[SUM]` 行、结束行 `0.000 ms  0/1146 (0%)  sender/receiver` 的字段顺序。

前端逻辑（图表 / 统计 / 评估文案）在 `static/js/monitor.js`（监测）与 `static/js/runTest.js`（快速测速）。改完 `docker restart iperf3-webui` 生效。

## ⚠️ 已知限制

- **Windows 服务端 UDP 仅单流**：官方已知 bug（[esnet/iperf#1354](https://github.com/esnet/iperf/issues/1354)，Cygwin 并行 UDP 流问题，修复 PR 未合并主线）。UDP 多流必报 `unable to read from stream socket: Resource temporarily unavailable`。本页选 UDP 时**自动锁定单流**；TCP 多流不受影响。Windows 做客户端 → Linux 服务端则多流 UDP 正常。
- **UDP 抖动/丢包率只在测试结束时结算**（iperf3 机制，区间行不含这两项），测试中显示「结束时结算」。
- **NAS 单流 UDP 发送速率上限约 200 Mbps**（iperf3 单线程发送端瓶颈，与网络无关）。更高速率的 UDP 压测建议反向：电脑做客户端 → NAS 做服务端。
- **浏览器不能直接启动本地程序**（安全限制），所以终端侧用「下载套件 + 双击编号脚本」作为最接近一键的方案。
- 内置 Flask 开发服务器，**仅限局域网使用**，请勿暴露公网。

## 📁 目录结构

```
├── app.py                  # Flask 后端：快速测速 + 监测 API + 输出解析器
├── env.yaml                # 主题配色 / logo 配置
├── templates/index.html    # 页面（全中文）
├── static/
│   ├── styles.css
│   ├── js/                 # monitor.js=持续监测；其余为上游快速测速模块
│   ├── logos/
│   └── downloads/          # Windows 套件 zip + 编号脚本
├── scripts/build-kit.py    # 重建/升级 Windows 套件
├── Dockerfile
├── docker-compose.yml
└── docs/screenshots/
```

## 📄 许可与第三方组件

- 本项目基于 [MaddyDev-glitch/iperf3-webui](https://github.com/MaddyDev-glitch/iperf3-webui) 修改，遵循 **MIT 许可**，原作者版权声明见 [LICENSE](LICENSE)。
- 套件内 [iperf3](https://github.com/esnet/iperf) 为 BSD-3-Clause 许可；`cygwin1.dll` 为 LGPL-3.0 许可（Windows 构建来自 [ar51an/iperf3-win-builds](https://github.com/ar51an/iperf3-win-builds)）。
