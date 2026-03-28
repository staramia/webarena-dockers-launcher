# webarena-dockers-launcher

轻量工具，用于一键管理 WebArena 的 4 个核心 Docker 服务：

- shopping
- shopping_admin
- forum / reddit
- gitlab

它封装了常见的启动、重置、状态查看和环境变量输出操作，目标是替代原始 WebArena 文档中较零散的手工命令。

## 适用场景

- 快速启动 WebArena 4 个核心站点
- 为 WebChoreArena / BrowserGym 准备本地站点环境
- 在实验过程中重复执行 `up` / `reset` / `status` / `env`

## 依赖

- Docker
- Python 3.10+

## 目录结构

```text
webarena-dockers-launcher/
├─ configs/
│  └─ webarena_core.json
├─ launcher/
│  └─ manage_webarena_core.py
├─ scripts/
│  ├─ webarena_up.ps1
│  ├─ webarena_reset.ps1
│  ├─ webarena_status.ps1
│  └─ webarena_env.ps1
├─ .gitignore
└─ README.md
```

## 配置

默认配置文件：`configs/webarena_core.json`

当前默认镜像与端口：

- shopping -> `shopping_final_0712:latest` -> `7770`
- shopping_admin -> `shopping_admin_final_0719:latest` -> `7780`
- forum -> `postmill-populated-exposed-withimg:latest` -> `9999`
- gitlab -> `gitlab-populated-final-port8023:latest` -> `8023`

如果你的镜像名或端口不同，可以直接修改 `configs/webarena_core.json`。

## 常用命令

### PowerShell

查看状态：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\webarena_status.ps1
```

启动并初始化：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\webarena_up.ps1
```

重置：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\webarena_reset.ps1
```

输出 WebArena / WebChoreArena 环境变量：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\webarena_env.ps1
```

### Python 直接调用

```bash
python launcher/manage_webarena_core.py status
python launcher/manage_webarena_core.py up
python launcher/manage_webarena_core.py reset
python launcher/manage_webarena_core.py env
```

## 支持的子命令

- `init-config`
  - 写出默认配置模板
- `up`
  - 创建或启动 4 个容器，并执行初始化配置
- `configure`
  - 仅执行初始化配置，不重建容器
- `reset`
  - 停止、删除、重建并重新初始化 4 个容器
- `stop`
  - 停止已有容器
- `status`
  - 查看容器状态
- `env`
  - 输出 `WA_*` 环境变量模板

## 示例

指定 host：

```bash
python launcher/manage_webarena_core.py up --host 127.0.0.1
```

增加预热等待时间：

```bash
python launcher/manage_webarena_core.py up --wait-seconds 180
```

## 说明

- 工具当前只覆盖 4 个核心站点，不包含 `wikipedia`、`homepage`、`map`
- `env` 子命令会为 `WA_WIKIPEDIA`、`WA_MAP`、`WA_HOMEPAGE` 输出占位值，便于先推进核心实验
- GitLab 启动较慢，工具内已包含基础健康检查和数据库恢复逻辑
