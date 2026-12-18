# 语音与图片意图理解升级

## 当前边界

integration/pipeline.py 把 instruction 与 perception 交给 A。adapter.run 构造场景，调用 SemanticCompiler（rule、llm、hybrid）、约束编译和 RobotTaskIRGenerator，再映射为 task.v1。对象 ID、位置、尺寸、属性和执行许可分别传入。动作映射包含抓取、放置、递交、推、倒、堆叠等，映射存在不能证明各动作已实测。modules/perception/service.py 的 observe_scene 只支持 mock，另有 observation_normalizer 和 Isaac 相机代码。

## 新增的离线预览

在仓库根目录运行 py -m pytest tests/contract/test_multimodal_preview.py -q。接入示例假定已有加载好的模型和相机函数。

~~~python
from modules.intent_understanding.multimodal import preview, chinese_asr

task = preview("command.wav", frame, transcribe=chinese_asr(model),
               perceive=observe_frame)
~~~

observe_frame(frame) 由感知侧提供，返回 perception.v1，含 quality.status 和 objects。只有真实质量检查通过才填 READY 或 OK。预览固定 rule，保留原编译状态于 diagnostics.preview.compiler_status，原 READY 改为 BLOCKED / PREVIEW_ONLY。没有接入执行链。ASR 回调返回同一句话的候选列表。Qwen 封装只取单句单结果，无法发现单次漏听否定词。多候选分歧先追问，可能增加误拒。指代规则仅覆盖少量词，可能误伤跨句“它”。

## 迁移顺序

1. 用 [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR) 转写普通话，记录原文和语音起止时间。手机为每次说话分配 request_id，同步保存照片、frame_id 和采集时间。先离线回放，检查跨请求错帧和物体移动。时间窗口通过移动场景实测确定。
2. 用 [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO) 将名词短语映射到检测框。先用固定词表做基线，再加入语句中的物体、参照物和目的地。中文别名映射到经验证的英文检测词。保留同类全部候选。普通 RGB 图仅提供框与二维关系，单独保存二维候选，禁止用假深度填 pose。接入现有三维编译器前，用同帧深度、标定及实例匹配获得对象 ID 和世界坐标。执行权限仍由感知与执行系统提供。
3. 两个红块和一个绿块时，“把这个放到绿色方块上”保留绿块目的地，追问“左边还是右边的红块？”下一轮只补目标槽位，重新核验场景与 ID。当前预览仅通用追问。借鉴 [KnowNo](https://arxiv.org/abs/2307.01928) 的候选集合思路，后续在独立校准集上确定集合大小和拒答规则，当前无统计保证。
4. 用 [Qwen3-Omni](https://arxiv.org/abs/2509.17765) 做直接音图对照，输入带编号的图和语音，限定输出动作、目标编号、目的地编号、否定及待确认项。拒绝不存在的编号。和级联方案共用验证器，单独统计模型耗时。

## 首轮实测设计

建议 5 位说话人 × 6 类场景 × 4 条指令，共 120 对。覆盖唯一目标、同色多物、否定纠正、遮挡、目标缺失和错帧。标注原文、动作、目标、目的地、禁止项及应否追问。按说话人和桌面布局隔离开发与测试数据。依次比较人工文本加标注场景、真实 ASR 加标注场景、人工文本加视觉输出、完整级联和直接音图。报告动作与两个 ID 同时正确率、否定漏识别率、应拒绝却放行数、可回答样本误拒率和端到端 P95。预览始终禁执行，评估放行要读封锁前的判定，不能拿最终 execution_allowed=False 当安全成绩。
