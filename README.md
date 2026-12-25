# 广东工业大学大学城校区 1:1 开放世界场景 · gdu-ucity-blender

基于 **Blender 3.6 LTS Python 自动化建模管线 + OpenStreetMap / 规划总平面图 / DEM 高程数据** 还原的广东工业大学大学城校区 1:1 开放世界场景。同时内置 **Three.js r160 + Draco Web 自由视角查看器**（仓库内已附带导出的 `viewer/campus.glb`，克隆即可在浏览器飞行漫游）。

> A 1:1 procedural Blender 3.6 open-world reconstruction of Guangdong University of Technology (University Town Campus), built from planning blueprints, OSM footprints, and DEM terrain data. Includes a ready-to-run **Three.js r160 + Draco Web free-fly viewer** right out of the box!

<p align="center">
  <img src="ref/phase7_web_overview.png" width="49%" alt="大学城校区全貌 Web 视角" />
  <img src="ref/phase7_web_southgate.png" width="49%" alt="南门广场视角" />
</p>
<p align="center">
  <img src="ref/phase7_web_library.png" width="49%" alt="图书馆视角" />
  <img src="ref/phase7_web_track.png" width="49%" alt="田径场视角" />
</p>

---

## 场景规模与成果

- **218+ 栋建筑**（层数按规划图真 `nF` 标注重算，校外含 256 栋真实 OSM 体块避免绿色孤岛）
- **路网与照明**：4500+ 段裁剪后路网、757 盏路灯、围墙与公交站/车棚/绿篱/坐凳/花池/旗杆避让布局
- **水体与地形**：湖盆平滑下挖与约 9.5 万㎡精确水平面、程序化草地与云层天空、SSR 湖面倒影
- **体育与标志建筑**：南门精模、田径场与记分牌贴图、篮球场/泳池/板球场、31 张命名楼匾额贴图字
- **性能优化**：静态合批（drawcall `3020 → ≈108`）、点光关阴影、自检可走率 `99.5%` / `0` 穿模 / `0` 悬空
- **Web 轻量化导出**：`viewer/campus.glb`（Draco 压缩，约 **9.3 MB**，约 120 万面）

---

## 快速开始

### 方式一：Web 自由视角查看器（无需安装 Blender，最快捷）

仓库内已包含完整的 `viewer/` 目录（含 `campus.glb`、`three.module.js` 与 Draco 解码器），只需 Python 3 即可启动：

```bash
git clone https://github.com/WZX73938-maker/gdu-ucity-blender.git
cd gdu-ucity-blender
python viewer/serve.py
```

自动在浏览器打开 **`http://127.0.0.1:8765/`**（仅监听本机回环地址）。

Windows 用户也可直接双击 **`启动Web查看器.bat`**。

| 按键 / 操作 | Web 查看器功能 |
| --- | --- |
| 点击画面 | 锁定鼠标自由环视（`ESC` 释放） |
| `W` `A` `S` `D` | 自由飞行移动 |
| `Space` / `C` | 上升 / 下降 |
| `Shift` | 加速飞行 |
| 滚轮 | 调整飞行速度 |
| `1` – `9`、`0` | 切换预设机位（南门/图书馆/教学区/中楼/田径场/宿舍/活动中心/行政楼/体育区/全景） |
| `R` | 返回南门起步点 |

### 方式二：在 Blender 3.6 LTS 中打开完整 `.blend` 场景并第一人称漫游

由于 **`gdu_ucity_phase1.blend`（约 121.5 MB）** 超过 GitHub 单文件 100 MB 限制，完整场景文件已托管在 **[GitHub Releases（v1.0.0）](https://github.com/WZX73938-maker/gdu-ucity-blender/releases/latest)**。

1. 下载并安装 **[Blender 3.6 LTS](https://www.blender.org/download/lts/3-6/)**（便携版解压至 `tools/blender-3.6.23-windows-x64/` 即可兼容根目录 `.bat` 脚本）。
2. 从本仓库 **Releases** 下载 `gdu_ucity_phase1.blend`，放在项目根目录。
3. Windows 双击 **`MENU.bat`**（总控菜单）或 **`启动漫游.bat`**（带第一人称控制器打开；直接双击 `.blend` 不带键盘漫游脚本）。
   - 或在 Blender 中打开 `.blend` 后，在 3D 视图右侧 **N 面板 → GDU → 「开始漫游」**。

| 按键 / 操作 | Blender 漫游功能 |
| --- | --- |
| `F5` | 开始漫游 |
| `W` `A` `S` `D` / `Shift` / 鼠标 | 移动 / 加速 / 转视角 |
| `F` | 切换自由飞行（`Space`/`E` 升，`C`/`Q` 降） |
| 滚轮 | 调整移动速度 |
| `N` / `B`（或 `PageUp` / `PageDown`） | 飞往下一栋 / 上一栋建筑 |
| `0` / `C` / `R` | 全校区俯瞰（再按返回）/ 回平视 / 回南门起点 |
| `M` | 显隐右上角小地图（左键点击传送） |

### 方式三：从源码脚本重新构建场景与导出 GLB

```bash
# 重新从规划图提取轮廓（如修改了 ref/plan/ 底图）
python scripts/gdu_extract_plan.py

# 使用 Blender 3.6 后台重建完整 .blend 场景（约 30~60 秒）
blender --background --python scripts/gdu_main_build.py

# 从 .blend 重新导出 Web 查看器用的 Draco GLB（约 6 秒）
blender --background gdu_ucity_phase1.blend --python scripts/gdu_export_web.py
```

---

## 目录结构

```text
gdu-ucity-blender/
├── scripts/                  # 核心构建脚本（地形/建筑/路网/景观/体育/漫游/导出/自检）
│   ├── gdu_main_build.py     # 一键重建入口
│   ├── gdu_export_web.py     # 导出 viewer/campus.glb
│   ├── gdu_extract_plan.py   # 规划总平面图轮廓配准与提取（已改为相对路径）
│   ├── gdu_camera_fps.py     # 第一人称漫游与小地图控制器
│   └── diag/                 # 一次性诊断与贴图生成脚本
├── viewer/                   # 独立 Three.js r160 Web 自由视角查看器
│   ├── campus.glb            # Draco 压缩校园场景（约 9.3 MB，开箱即用）
│   ├── index.html / main.js  # 页面与自由飞行相机控制器
│   ├── serve.py              # 纯标准库本地静态 HTTP 服务
│   └── lib/                  # 离线 Three.js 与 Draco 解码器
├── data/                     # 烘焙数据、OSM 原始数据、DEM 点位与匾额/记分牌贴图
├── ref/                      # 渲染截图、规划参考图与已解锁总平面 PDF
├── docs/                     # 交接文档、布局调研与性能基线报告
├── index.html                # 场景总览面板（含截图画廊）
├── campus_layout.html        # 校区布局调研报告
├── MENU.bat / 启动漫游.bat / 启动Web查看器.bat / build_phase1.bat
└── README_使用说明.txt        # 原始中文纯文本说明（保留归档）
```

> 说明：仓库 `.gitignore` 已排除本地便携版 `tools/`（1.49 GB）、旧备份 `archive/` 与 `*.blend` 大文件；完整 `.blend` 场景文件请前往 **Releases** 下载。

---

## 延伸文档

- [详细交接文档 `docs/交接文档_HANDOVER.md`](docs/交接文档_HANDOVER.md)
- [校区布局分析 `docs/campus_layout.md`](docs/campus_layout.md)
- [性能基线 `docs/阶段7.3_性能基线.md`](docs/阶段7.3_性能基线.md)

---

## 数据来源与许可

- 校园基础矢量与周边建筑轮廓参考 **OpenStreetMap** 数据（© OpenStreetMap contributors, ODbL）。
- 规划平面参考资料来源于公开批后公布图（仅用于个人学习与非商业三维可视化演示）。
- 本项目构建脚本与 Web 查看器代码：
  - 作者：**WZX73938-maker**（<wzx73938@gmail.com>）
  - 许可证：[MIT License](LICENSE)
