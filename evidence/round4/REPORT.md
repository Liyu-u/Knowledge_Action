# 第四轮 手机端与云端联合验证

Android 模拟器调用 Agent.run，llm / quality / auto，通过已配对网关使用 DeepSeek 和 Isaac Sim。正式运行入口变更在手机端，云端沿用原程序，开机后启动了已有 worker 和网关。网关所需模型密钥仅在进程环境中提供，未写进 APK。重启实例后仍需启动服务。

## 对照记录

- v0.4.2-stable APK 的红块任务在理解阶段丢失支撑面，未提交动作，见 round4-old-red.log。此前历史也有成功记录，不能推断旧版必然失败。
- 新版红块到中间 run-ba03979290a64e41ad7faa80e1d2234d，执行器记录 72243 毫秒。蓝块到右侧 run-d8443d48ecc44aeca1e3c80313ffef4f，65515 毫秒。两次均触发 llm_grounded_role_protection。均通过独立验证，未使用规则回退。蓝块未做旧版在线对照。
- 固定 tests/round4_candidate.json 的模型输出，使用 run-8f95 和 run-ba039 两份观测，分别调用第三轮和当前 SemanticCompiler，见 round4-paired.log。两份旧结果均缺少支撑面，两份新结果均匹配 zone_center。该对照仅覆盖 A。
- 修复仅适用于唯一同名目的地、相同描述和空间条件、冗余类别导致无法匹配的 PLACE 事件。仍由原场景匹配和验证器最终决定。
- 手机在首次提交和重试时核对直接放置的物体尺寸、目的地与中心落点占用，按相机观测做平面估计。用执行后历史帧测试已占用落点，未在云端主动制造碰撞。区域遮挡、相机误差、机械臂扫过范围与动态避障仍需独立验证。
- 未接入实验版多步搜索和动态重规划。两次在线成功仅证明这两个任务可行，不能估算总体提升。未验证实体手机或实体机械臂。
- 126 项测试、18 个子测试通过。Android 24 项离线、回放和恢复通过。APK SHA256 为 E1B02ACB99EC5CCE4E428EE57224EA3DD533E5835DCD386998C1CA9097DA6198。

~~~powershell
py verify_live_run.py evidence/run-ba03979290a64e41ad7faa80e1d2234d evidence/run-d8443d48ecc44aeca1e3c80313ffef4f
py -m pytest -q --ignore=build
~~~
