> 历史记录。当前运行步骤见 [v0.4 运行说明](PHONE.md)。

# [当前版本 0.4 端侧运行与验收](PHONE.md)

以下为旧版文档。

# [历史版本 0.3 手机直连说明](DIRECT.md)

以下为旧版开发记录，0.3 无需本地服务或端口转发。

[当前手机工作台 v0.2 启动与验收](WORKBENCH.md)

# 言出必行 · 动作原型 0.1

从 CodeArts 工程工作目录迁入 modules、integration、contracts 的核心代码与契约测试，来源 HEAD a85e060fd203ee38a76696d1a389c66d6ca94fed。未迁入密钥。语言、视觉和历史经验尚未接入 App。

## Windows USB 调试

手机启用 USB 调试并授权电脑。用 PowerShell 在本目录执行

```powershell
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
$adb="$env:ANDROID_HOME\platform-tools\adb.exe"
.\gradlew.bat :mobile:assembleDebug
& $adb install -r mobile/build/outputs/apk/debug/mobile-debug.apk
& $adb reverse tcp:8765 tcp:8765
py motion.py
```

已构建 APK 可跳过 Gradle 命令。构建使用 JDK 17、SDK 36。重插 USB 后重新 reverse。接收端仅依赖 Python 标准库。另开终端运行 py -m pytest -q 检查契约和传输。

打开言出必行，竖握校准，按住发送，松开后电脑显示 STOP。录制会自动重新校准，无需按住，保存后点回放。仅保存最近一段，最长 30 秒，暂停应用会结束录制。离线可录制，回放输出在电脑终端查看。

## 协议与边界

电脑只监听 127.0.0.1:8765，单连接。握手 M，手机约每 40ms 发送一行 JSON 单位四元数 [w,x,y,z] 或 stop。基准逆乘当前姿态，局部轴直接对应工具轴。接收端限相对角 45°，超过 220ms 没有新帧即失效。STOP 表示停止下发新目标，不是物理急停。仅用于仿真。

在安装原工程兼容 Isaac Sim 的图形环境下，用其 Python 运行 motion.py --isaac 替代普通接收端。实验入口复用 OmniDriver，固定初始位置，叠加相对姿态。尚未实测 Franka 状态格式、坐标轴映射和跟随误差。不要接真实硬件。

## 验收记录

Android API 37 模拟器安装启动，发送及停止记录见 motion.log，保存后冷启动回放见 replay.log。模拟器姿态变化很小，下一步用真机做单轴正负 15° 和回零测试，再对照 Isaac 末端实测姿态。




