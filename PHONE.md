# 言出必行 0.4 · 端侧智能体

安装 mobile/build/outputs/apk/debug/mobile-debug.apk。支持 Android 8 及以上的 arm64-v8a 和 x86_64 设备。无须配对即可使用工作台的 15 个本地 Mock 场景、离线自检、动作录制和本地回放。点击顶部「进入云端 Isaac Sim」才需要网络和配对码。已有配对可以沿用。需要换码时在工作台底部选择仿真服务器配对。

## 执行边界

Android 原生界面调用 Chaquopy Python 3.11。prepare_phone.py 在构建目录中复用原项目 modules、integration、contracts、demo。原版 A 规则引擎的模型使用纯 Python Pydantic 1.10.26 和 phone_models 兼容层，未接入在线 LLM。B 在本机生成策略，D 在本机使用 TraceCoder 复核。离线自检按原版场景预期核对 15 条默认指令及 9 条快捷指令的终态。

服务器 gateway.py 仅开放 frame、sim4、receipt，原版云端 desk、live 和 motion 接口已停用。客户端版本需同步升级。仿真服务器只负责观测、检查执行请求、运行 C 和返回物理执行证据。TLS 443、原有服务器配对码与启动方式沿用。运行 Isaac Sim 仍然需要 GPU。服务器重启步骤见下文。

提交前保存计划，掉线后点击查询上次任务。该按钮只查询，不重复执行。若断网恰好发生在服务端接收计划前，需要管理员先查日志和队列再处理未决请求。执行成功后手机私有目录 files/runs 下保存观测、任务、策略、执行和反馈。低帧率画面仅用于现场观察。动作示教仍未连接机械臂。相机拍照和语音输入尚未开发。

## 构建

在 Windows 安装 JDK 17、Android SDK 36 和可通过 py -3.11 调用的 Python。执行 gradlew.bat :mobile:assembleDebug。首次构建须下载 Gradle 和 Chaquopy 依赖，纯 Python wheels 已保存在 mobile/wheels。preview.cmd 仅用于开发机安装模拟器。

## 服务器重启

在服务器检查 /data/stu_01/workspace/live-runtime/active 和 inbox。若有遗留任务先核对，不重复提交。只启动缺失的进程。

1. bash /root/ka-mobile/cloud_worker.sh，检查 /opt/vera-school-v2-20260917/logs/mobile-*.log 的 WORKER_READY。
2. bash /root/ka-mobile/cloud_camera.sh，确认 /root/ka-mobile/current.jpg 持续更新。
3. cd /opt/ka-app 后执行 nohup bash gateway.sh >>gateway.log 2>&1 </dev/null &。网关绑定 443 后降权至 kaapp。检查 gateway.log，确认 Gateway ready。



