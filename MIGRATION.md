# 电脑端到 Android 等价迁移

基准为 CodeArts a85e060fd203ee38a76696d1a389c66d6ca94fed。保留原云端模型、Isaac Sim 和手机本地 ABCD 调度。R 和新增动作留到等价验收之后。

1. 核对电脑源码、模型调用方式和手机打包差异。比较相同 24 条任务的语义、对象、步骤、反馈、重试、停止原因。
2. 保持离线工作台与旧 sim4 可用。复用原有意图编译、策略校验、TraceCoder 和补丁检查。用已配对的 TLS 网关适配云端模型调用，APK 不保存供应商密钥。智能模式缺服务时明确失败。
3. 以任务号和尝试编号串联执行证据。中断只查询，不重复执行。停止、观测缺失、能力不支持、补丁无效均不允许继续下发。
4. 分开验收桌面原版、打包后 Python、Android 模拟器、真实模型与 Isaac Sim。模拟结果不能替代在线成功。保留所有原始证据。

## 2026-12-18 在线验收更新

原服务器已恢复，Android 模拟器通过配对网关接入 DeepSeek Flash 和 Isaac Sim。下文早期记录的超时和未部署状态已经更新。服务进程使用临时注入的凭据，重启须重新配置 KA_MODELS=1、KA_STRATEGY_PROVIDER=deepseek 以及两组模型变量。未开启物理失败重试 KA_RESUME。

同一左红块搬运到中区任务两轮通过。首轮回执中断后仅查询恢复，D 首次调用失败，后续调用成功。更新 TLS 关闭和回执重查后，第二轮完整通过，D 一次成功。两轮执行器耗时分别为 74539 和 74752 毫秒。两轮均无安全事件。无真机、复杂任务或失败修复结论。

复查命令为 `py verify_live_run.py evidence/run-bd09975bbc7243df8857d9694a54559c evidence/run-67caa8f8a3cc40e1afcece6ed3852545`。

## 0.4.2 统一调用与复现记录

Android 在线页面只调用一次 engine.run_task。离线 demo.runner 和在线 RemoteRun 均使用 integration.pipeline.run_pipeline。手机负责 A、B、D 与重试循环。Java 负责 TLS 通信和未完成任务的持久化。旧版 plan 和 evaluate 供历史审计脚本与恢复查询使用。中断后的查询不会提交新动作。

云端页面提供规则、智能、混合三种模式，支持按服务器默认值规划或选择零次、一次、两次策略审查，并可指定自动、复杂、专家复核。运行记录页可查看本机最近 30 次新版仿真执行的任务、策略、回执、验证及前后观测。云端模型凭据仍留在服务器。

- Windows 测试 83 项和 18 个子测试通过。原桌面与手机打包代码对照 24 个入口，选定字段零差异。模型调用、失败补丁和网关权限测试使用替身。
- Android 模拟器已安装 0.4.2。独立测试 APK 执行应用内 24 项自检和共享入口回放。测试用历史观测和执行记录，将任务号和摘要绑定到本轮计划，再查询一次。合计仅提交一次。回放没有驱动物理仿真。
- 服务器 117.50.85.216 的应用端口 443 和管理端口 23 均连接超时。尚未部署新版网关、验证在线模型或运行真实 Isaac Sim 修复。原网关的单目标和三个区域限制未放宽。没有验证真机。
- 构建和验收命令如下。先执行下文的桌面对照命令，再构建 APK。测试包不包含在主 APK 内。

~~~powershell
.\gradlew.bat :mobile:assembleDebug :mobile:assembleDebugAndroidTest --offline
adb -s emulator-5554 install -r mobile/build/outputs/apk/debug/mobile-debug.apk
adb -s emulator-5554 install -r mobile/build/outputs/apk/androidTest/debug/mobile-debug-androidTest.apk
adb -s emulator-5554 shell am instrument -w lab.motion.test/lab.motion.MigrationTest
~~~

## 0.4.1 交付与复核

- APK 位于 mobile/build/outputs/apk/debug/mobile-debug.apk。工作台继续运行原版 run_pipeline 和 Mock。进入云端 Isaac Sim 后默认使用 sim4。勾选智能模式使用 sim5。未配对时需要先配对。
- 手机负责构建 A 提示、编译语义、场景关联、B 规划和审查调度、校验、D 分析和修复决策。网关的 model 通道只提供模型传输及原 CodeArtsStrategyClient 的 generate/review。后者包含原 CLI 提示组装和结果解析，仍属于服务端适配部分。手机端异步收发与电脑端同步循环共用 retry_stop_reason。
- 手机保存每轮 plan、decision 及原六份证据。修复请求使用新编号并引用上一轮，保持原始 JSON 数值表示。中断后查询不再下发修复。SAFE_STOP 禁止自动重试。服务重启后旧修复权限失效。未决任务若在发出前断网，仍须由管理员核对队列。
- 原 TraceCoder passed 与落区 inside 分开保留。新增 verified 要求两者通过，智能模式还要求 D 有成功模型调用且没有回退。此指标只涉及现有单物体平面落区任务。
- 验证命令在仓库根目录运行。对照脚本会重建 mobile/build/phone，在独立 Python 进程中读取桌面 demo.server 及手机打包后的 demo.runner。仅归一化 UUID，按场景与入口比较任务、执行步骤、约束、重试和终态等选定字段。结果写入 build/parity.json。APK 需要在脚本之后构建。

~~~powershell
py verify_migration.py D:\CodeArts_embodied_ai\codearts-embodied-ai\codearts-embodied-ai
py -m pytest -q
.\gradlew.bat :mobile:assembleDebug --offline
~~~

当前离线 24 个入口零差异，含一项修复一次成功。Android x86_64 模拟器内置 24 项自检通过。模拟模型返回和本地队列替身用于接口测试。未验证真机、在线模型、物理恢复、网络中断时的端到端效果。

## 云端联调条件

保留原 frame、receipt 和 sim4。新版网关需同时更新 gateway.py、model_gateway.py 及共享模块。服务使用受限 kaapp 身份，需要隔离的 CodeArts CLI 运行环境、已登录的原模型服务和原仿真队列。不要把任何服务密钥写入 APK、Git 或日志。网关仅在 KA_MODELS=1 时允许模型调用，需在服务环境配置以下项目。

|变量|含义|
|---|---|
|RIA_DEEPSEEK_API_KEY、RIA_DEEPSEEK_BASE_URL、RIA_DEEPSEEK_MODEL|A 原有模型，默认 DeepSeek 地址|
|TRACECODER_LLM_API_KEY、TRACECODER_LLM_BASE_URL、TRACECODER_LLM_MODEL|D 原有模型，使用兼容的 HTTPS chat/completions 地址|
|CODEARTS_CLI、CODEARTS_STRATEGY_AGENT、CODEARTS_STRATEGY_MODEL、CODEARTS_STRATEGY_POLICY|沿用电脑端 CLI、代理、模型和审查档位 planner / quality / max|
|KA_RESUME|默认关闭。仅在隔离仿真环境确认 worker 支持同一场景新尝试编号、最新 RGB-D 及安全检查后设为 1|

验收顺序为先 sim4 回归，再 sim5 单任务，检查 A 请求编号、B 来源与审查、C 两项摘要、D 调用记录。最后在隔离仿真测试失败修复、掉线只查、旧请求重放拒绝、停止后零动作。保留单目标与三个目标区域限制。当前 117.50.85.216:443 连接超时，尚未更新线上服务，以上为待验证步骤。
