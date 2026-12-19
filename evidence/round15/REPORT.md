# 第 15 轮本地集成

对照 ee74f5b。手机新增动态相对放置入口，网关仅接收任务编号和指令，向 Isaac 队列提交独立任务类型。客户端保留待确认编号，重查复用原编号。重放与编号冲突经过测试。原固定区域入口回归通过。

本地用受控模型与 worker 替身执行意图解析、规划、重采、派发和释放后验证，覆盖正常、过期帧、参照物移动、缺少完整轨迹、异常停机及物体漂移。进步是调用边界已打通。物理成功率尚无新测量。

部署需在实际稳定版 worker 注册 ISAAC_RELATIVE。由同一 world 的 worker 实现 capture_rgbd、plan_full_trajectory、execute_checked_trajectory、capture_after_release，在持有该世界的执行权期间调用 run_relative_job。先发布 relative.json 再原子发布 complete.json，并保留原有安全事件。网关开关 KA_RELATIVE 默认为关闭。
