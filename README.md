# PicKit · 图片批处理

Windows 上的轻量批量图片工具：转格式、改尺寸、压缩、批量重命名，一个窗口搞定。
常驻托盘 + 全局快捷键，在资源管理器里选中图片按一下就自动进列表。

![PicKit 界面](assets/screenshot.png)

## 功能

| 功能 | 说明 |
| --- | --- |
| 批量转格式 | 输出 JPG / PNG / WebP / AVIF / BMP / TIFF；输入支持 JPG、PNG、WebP、BMP、TIFF、GIF、AVIF、ICO 等 Pillow 能读的格式 |
| 批量改尺寸 | 宽、高只填一个时，按原图长宽比自动计算另一个；支持「保持比例」「拉伸」「填充裁剪」，可选不放大 |
| 批量压缩 | 质量 1–100；可设置目标体积（KB），自动降质量逼近；PNG 可减色压缩 |
| 批量重命名 | 模板 `{name} {index} {date} {time} {format} {folder}`，起始序号、补零位数、大小写、查找替换，列表里实时预览 |
| 输出方式 | 覆盖原图，或保存到新文件夹（可保留子文件夹结构、保留 EXIF） |
| 结果对照 | 每行显示「尺寸 → 新尺寸」「大小 → 新大小（增减百分比）」「格式 → 新格式」，失败显示原因 |
| 移除单张 | 每行末尾的 × 点一下直接移除该行；也支持 Delete 和右键菜单 |
| 抓取选中文件 | 资源管理器里框选/单选图片 → 按 **Ctrl+Alt+I**，自动加入列表并弹出窗口 |
| 开机启动 | 设置里勾选，写入当前用户启动项，登录后静默进入托盘 |
| 轻量/快启动 | 窗口约 0.4 秒出现；常驻后靠快捷键唤醒，无启动等待 |

## 快速开始

1. 运行 `dist\PicKit\PicKit.exe`（或先执行 `install.ps1` 安装到用户目录并创建桌面快捷方式）。
   1. 把图片或文件夹拖进窗口（也可以「添加图片」「添加文件夹」「粘贴」）。

2. 右侧设置输出格式、尺寸、压缩、重命名和输出位置。
3. 点「开始处理」，完成后在列表里看到每张图的结果；失败会单独提示。

## 快捷键

| 快捷键 | 作用 |
| --- | --- |
| **Ctrl+Alt+I** | 全局：抓取资源管理器里选中的图片（可在「设置」里改） |
| Ctrl+O / Ctrl+Shift+O | 添加图片 / 添加文件夹 |
| Ctrl+V | 粘贴剪贴板里的文件 |
| Delete | 从列表移除选中项 |
| F5 / Ctrl+Enter | 开始处理 |

## 覆盖原图时会发生什么

- 输出格式不变：先写临时文件，再原子替换原文件，不会留下半个文件。
- 输出格式变了（例如 PNG → JPG）：新文件写好后，原文件移到**回收站**，可随时还原。
- 覆盖前每次都会弹确认框。

## 开机启动

在「设置」里勾选「开机时自动启动（最小化到托盘）」。程序会写入
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，启动参数为 `--minimized`。
如果把程序目录移动了位置，请先取消勾选、再重新勾选一次，让启动项指向新路径。

## 发布 / 拷到别的电脑

```
release/
└── PicKit-Setup-1.0.exe   ← 唯一的安装包（约 20 MB，单文件）
```

双击安装包 → 选择安装位置（默认 %LOCALAPPDATA%\Programs\PicKit）→ 勾选是否创建桌面快捷方式
→ 安装进度 → 可直接运行。卸载用安装目录里的 uninstall.bat，或控制面板「应用和功能」。
安装包源码在 `installer/Setup.cs`，用 csc 编译，不依赖第三方打包工具。

## 安装到本机（可选）

```powershell
# 复制到 %LOCALAPPDATA%\Programs\PicKit，并在桌面和开始菜单创建快捷方式
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

## 目录结构

```
PicKit/
├── PicKit.pyw            源码启动器（用 pythonw 运行，无控制台）
├── launcher.py           打包入口
├── app/
│   ├── main.py           入口、单实例、参数
│   ├── ui.py             主窗口与设置对话框
│   ├── imaging.py        Pillow 解码/缩放/编码（唯一依赖 Pillow 的模块）
│   ├── worker.py         批量任务与进度事件
│   ├── naming.py         命名模板与重名处理
│   ├── winapi.py         剪贴板、热键、启动项、回收站、单实例 IPC
│   ├── selection.py      抓取资源管理器选中文件
│   ├── tray.py           托盘图标
│   ├── icon.py           程序图标绘制
│   └── settings.py       设置持久化
├── assets/app.ico
├── vendor/               依赖（Pillow / pystray / tkinterdnd2 / PyInstaller）
├── tools/                自测、取样、打包辅助脚本
├── dist/PicKit/          打包产物（exe + _internal）
├── build.ps1             重新打包
└── install.ps1           安装到用户目录并建快捷方式
```

## 开发与测试

依赖已放在 `vendor/`，直接运行即可；本机 pip 受沙箱限制，用 `tools/fetch_deps.py`
从 PyPI 拉轮子解包（会绕过 pip 的临时目录重命名）。

```powershell
python tools\selftest.py    # 尺寸/格式/压缩/命名 单元检查
python tools\e2e.py         # 批量处理 + 覆盖模式 端到端
python tools\ui_smoke.py    # 真实窗口里跑一次批处理
python tools\grab_test.py   # 热键 -> 剪贴板 -> 列表 全链路
.\build.ps1                 # 重新生成 dist\PicKit
```

## 已知边界

- **HEIC/HEIF** 输入需要额外的 `pillow-heif`（默认没打包，避免多出 25MB）；需要时可以把它装进 `vendor/` 再打包。
- GIF / 动画 WebP 只取第一帧。
- 抓取选中依赖文件管理器对 `Ctrl+C` 的响应（资源管理器、桌面、多数第三方文件管理器都支持）；
  如果某个环境不响应，用「粘贴」把已经复制的文件加进来。
- 安装包约 43MB，主要来自 Tk 与 Pillow。
