> 历史记录。当前运行步骤见 [v0.4 运行说明](PHONE.md)。

# Android 0.3 手机直连

安装 mobile/build/outputs/apk/debug/mobile-debug.apk，首次启动输入 32 位配对码。管理员在服务器 /root/ka-mobile/access 查看，仅私下分发。手机本机保存，清除应用数据可解除本机配对。共享配对码泄露时需在服务端轮换并重启网关。不要输入 SSH 密码。

工作台顶部蓝色按钮进入 Isaac Sim，底部为云端 Mock。云端 Isaac 支持单个方块到指定分区的规则指令。示例“把左边的红色方块放到中间区域”。提交后留在当前页面等待，超时先查服务端 evidence，避免重复执行。实时画面为低帧率预览。动作页支持校准、录制、回放和上传，网关只接收姿态，不驱动 Franka。

手机通过 TLS 443 与服务器直连，不依赖电脑上的 Python 或 USB。应用信任 mobile/src/main/res/raw/cloud.crt，服务器更换地址或证书时需同步更新客户端。preview.cmd 只负责在电脑模拟器安装和打开应用。

## 服务器重启

在服务器检查 /data/stu_01/workspace/live-runtime/active 和 inbox。若有遗留任务先核对，不重复提交。只启动缺失的进程。

1. bash /root/ka-mobile/cloud_worker.sh，检查 /opt/vera-school-v2-20260917/logs/mobile-*.log 的 WORKER_READY。
2. bash /root/ka-mobile/cloud_camera.sh，确认 /root/ka-mobile/current.jpg 持续更新。
3. cd /opt/ka-app 后执行 nohup bash gateway.sh >>gateway.log 2>&1 </dev/null &。网关绑定 443 后降权至 kaapp。检查 gateway.log，确认 Gateway ready。

服务端运行规则解析、规划、Isaac Sim 执行和 TraceCoder 反馈。执行证据位于 /opt/ka-app/evidence/。管理员本机旧版中转程序不参与。

