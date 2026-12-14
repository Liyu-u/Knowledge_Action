> 历史记录。当前运行步骤见 [v0.4 运行说明](PHONE.md)。

# 手机工作台 v0.2

Windows 在项目根目录双击 preview.cmd。只开一台模拟器。脚本编译安装 APK，转发 8766（任务）和 8765（动作），启动缺失的本机服务。首次启动服务若稍慢，请点重新连接。Android Studio 后续可运行 mobile。模拟器重启后需重新转发。

真机连接后在 PowerShell 运行以下命令。电脑服务未运行时分别在两个终端执行 py workbench.py 和 py motion.py。

    $adb="$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
    & $adb -d install -r mobile/build/outputs/apk/debug/mobile-debug.apk
    & $adb -d reverse tcp:8766 tcp:8766
    & $adb -d reverse tcp:8765 tcp:8765

工作台点击蓝色场景名切换，编辑指令，运行后展开各轮诊断。尝试 TraceCoder 修复、持续抓取失败、同名方块三种场景。最近十次记录保存在应用本地，清空记录不影响动作录制。动作示教独立运行，返回键回到工作台。

demo/runner.py 和 scenarios.py 迁自原项目 demo/server.py 本地运行逻辑与预设，工作台使用规则解析、本地规划、MockBackend 和独立 TraceCoder 反馈。场景图是初始位置示意，非直播。未接入云端账号、在线模型或 Isaac 物理执行。用 py -m pytest -q 验证契约及预设。

## 云端 Isaac Sim
工作台点击「进入云端 Isaac Sim」。控制通道 8767，仅监听本机。Android 使用 adb reverse，电脑运行 py -3.11 live.py（依赖 paramiko，交互输入 SSH 密码，需已核对 known_hosts）。当前连接运行时不要重复启动。用 preview.cmd 启动模拟器会恢复端口转发。云端与本地 Mock 分开，云端记录在 evidence/<run_id>。

服务器重启后先检查任务队列和已有进程，运行 bash /root/ka-mobile/cloud_worker.sh，确认 /opt/vera-school-v2-20260917/logs/mobile-*.log 中 WORKER_READY，再运行 bash /root/ka-mobile/cloud_camera.sh。重启本机 live.py 建立新 SSH 会话。低帧率画面通过 RTSP 转 JPEG 后由 SSH 传输，图像断流可能停留在上一帧。当前仅支持规则可识别的单方块移入分区。场景保留上次位置，提交前核对当前布局，勿自动重发超时任务。

