# 动态放置末轮联调

基线 1afb4c1。基线 198 项和 18 个子测试通过，本轮 206 项和 18 个子测试通过。未改线上服务。

## 实际变化

- 两个先失败的队列反例修复后均通过。首步参照物单独移动时允许空手作废轨迹并重算一次，第二步结束的两帧还要满足第一步的方向、边缘间距和支撑高度。第二步发生变化保守停止。遮挡要求澄清，采样期间标定变化停止。队列使用合成观测和运动替身。
- 连续地面只在明确启用时根据可见平面取搜索范围，仍复核完整落点和余量。普通桌面继续要求看到四边。新增凸起、缺测、凹陷和正常平面对照。
- 三次真实 DeepSeek 意图调用。pair.json 保存两条子句，另一个意图由三种布局复用。未测在线策略生成或在线反馈模型。

## 隔离 Isaac 验收

两次独立采集各 40 帧，80 帧相机质量 READY。每次仅取变动前后相邻两份保存的深度样本进入本地准备流程。原桌面配置 4 帧均无法确认边界。连续地面配置 3 帧可准备，1 帧被其他物体阻挡。outward.json 中实测位移 57.89 毫米，候选位移 58.13 毫米。inward.json 保留负例。

三次独立云端运行使用同一个模型解析结果和实时相机，读取六个方块的碰撞几何。motion-baseline.json 和 motion-outward.json 各得到八段空臂规划，分别 851 和 849 个采样点，最低请求高度 14 厘米。motion-inward.json 在规划前拦截。每布局一次，物理派发零次。不可推断实际搬运成功率。夹爪自由度告警仍在，尚缺带物完整轨迹、实际控制、释放后双帧验收及手机入口接入。未达到 L2。

## 复验

在隔离工作目录放置实验脚本、isaac_render_clock.py、joint_path_timing.py 和 integration/experimental 目录副本（目录名 experimental），使用稳定版 worker 的 Isaac Python 环境。用 outward.json 中的 intent 字段另存 live-layout.json。在不同输出目录运行 round19_rgbd_probe.py results.json --save-pair --offset 0.06 或 -0.06，本地用 python -m experiments.isaac.paired_ground 数据目录 复算。用 round20_cumotion.py path.json --intent live-layout.json --offset 0 或 0.06 或 -0.06 复验云端规划。未传意图时保留原三点接近实验。原始 RGB-D 仅在本地 build 和云端临时目录，未入库。
