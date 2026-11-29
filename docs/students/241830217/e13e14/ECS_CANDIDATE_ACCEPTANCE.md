# E13–E14 组级候选 ECS 固定输入验收（成员 C）

日期：2026-11-29。实际运行 SHA：`53140c96174a99aa9f7d66538bb8b975121bafdb`。A 已授权本轮使用该 SHA；tomlc99 六产物正式 Profile 单独补验。个人五轮跨机验收仍绑定 `a5e32dd` 及原 B13 部署，不移植为组级候选结果。

**结论：PASS_FIXED_INPUTS_WITH_OFFLINE_H3_SUPPLEMENT。** 本文为本轮固定输入运行及原件核验的登记，不是组级发布签署；待组员复核，`group_release_acceptance=false`。

## 1. 环境与执行边界

独立 detached worktree，Compose project `e14-candidate-53140c9-20261129t074105z-276824`，loopback 18481–18484 / 18495。基础镜像 `sha256:d55b3cd74cff62cb18e72bdfa7fb23b5f1b9fcd04b7b2ba49b3df372a5c05017`，复用已冻结 ECS 基础镜像及原样例。首次 Git fetch 超时，完整 Git bundle 离线导入后运行，源码前后记录一致、tracked status 为空；Windows sidecar CRLF 经脚本处理。Runner SHA256 `4f16405829940c8743ed1346000bbbc98ff4ad32ae2c68763cc873dbfebe0ed0`。新 Job/Trace，未修改候选生产源码。只停止本轮独立 EChecker，最终 Compose down 成功。

## 2. 结果

| 门禁 | 结果及范围 |
| --- | --- |
| 冷启动 / 离线 / 契约 | 9/9、116/116、10/10 PASS |
| H3 | tiny-AES-c 原固定 C0/C1，五阶段 SUCCEEDED，177 项产物，最终 findings=[]，验证 accepted；下游 orchestrator |
| C4 | 0.01s 构建超时、任务路径进程检查及文件稳定性、新任务恢复；不声称全 BuildKit daemon 证明 |
| C6 | 临时假密钥日志探针检测、脱敏、清除后复扫，非配对项目注入；源/历史/镜像及 3220 文本日志扫描 0 命中/0 错误 |
| C7 | 无效 base 失败、独立成功 Job、原件不变；真实交叠另见下项 |
| C8 | 本地受限 loopback API：202/202/409/403/202；同键同 Job、异请求拒绝、完成后重放；私有 Store 1 Job，226 下载、245 HTTP 记录 |
| E14 普通四服务 | 五阶段、超时、健康恢复、角色日志与连续性通过 |
| E14 真实 Job 交叠 | 真实第二 Job HTTP 409 EXEC_JOB_BUSY，构建目录未产生，原 Job 继续完成；247 产物、11 子容器、全范围 MISSING=0 |
| E14 下游超时 | 实际 worker 20s 超时，精确 ID/name 清理查询为空，旧 Job 拒绝，新 Job 247 产物、11 子容器 |
| E14 单服务故障 | EChecker outage SERVICE_UNAVAILABLE，原容器恢复，另外三角色不重启，旧 Job 拒绝，新 Job 247 产物、11 子容器 |
| 清理/证据 | 本轮 Compose down，归档复算通过 |

C4/C7/C8 与 E14 运行均使用已具备固定输入的受控用例，不以此冒充正式 tomlc99 六产物验证或新跨机验收。组级候选 CI 的 5/5 workflow 已核实，运行号见索引。

## 3. H3 附加核验异常与闭环

原 Job `job-9939284df52c412d8db7ba1168995155` / `trace-f78be286429449c6b5733851c7318e46` 已完成五阶段；原 runner 附加核验误遍历 findings.json 报告对象而非 findings 数组，TypeError 导致原 final-status 保持 `FIXED_GATES_COMPLETED_H3_NOT_PASSED`。07:52 UTC 独立补验回执检查原请求、候选、C0/C1、镜像、177 产物、最终 findings=[] 与 validation accepted。未改原件、未重跑。随后对上传原始总归档和回执作离线字节级审计再次通过。

## 4. 原件索引及审计

原件私下留存，公开仓库仅登记索引/摘要。详见 [ECS_CANDIDATE_EVIDENCE_INDEX.json](ECS_CANDIDATE_EVIDENCE_INDEX.json)。

| 原件 | 字节 | SHA-256 |
| --- | ---: | --- |
| e13e14-candidate-241830217-53140c9-20261129T074105Z-276824.tar.gz | 1421341 | `a57b801ee55ef4a53a000816628705408a34c20726ce991394e0a2a6e98db036` |
| e13e14-candidate-241830217-53140c9-20261129T074105Z-276824-h3-offline-supplement-20261129T075215262835Z.json | 2088 | `40169d49a49fc4bf1f1e26d357185342c09c41fb05540423fbc54b1d8b4e4975` |
| a13-candidate-53140c9-ecs-independent-audit-20261129.json | 24291 | `a22f35477fa6ef9c549fefdde7ffd899d4da601a09cccb63c1853dbd3fc8a4f2` |

总归档 3365 个普通文件（3364 manifest 项及 manifest 自身），无重复路径、链接或路径逃逸；3364/3364 字节及 SHA 对应。14 个 Job（9 成功、5 预期失败）的 2194/2194 产物引用及 88 项阶段引用复算通过、69 组实际 exec/inspect 原件的容器 ID/镜像/隔离挂载/退出清理记录相符；C8 245/245 原始 HTTP 记录、226/226 下载与服务端原件相符；E14 三个真实成功 Job 的 18 组请求响应绑定及原报告摘要一致。独立读取归档的 409 原响应、超时 inspect/清理观察、故障前后容器身份与旧请求拒绝原件。4 条旧请求的 422 状态取运行门禁 summary，独立核验响应正文及身份。归档省略 .git 内部字节，无法重新检查包含这些内部文件的完整历史快照，只引用现场门禁结果。扫描为有限模式检查，非全量密钥安全证明。

## 5. 交付边界

保留原始运行身份及失败记录；H3 补验和字节审计不等于新的实时运行或组员独立 Review。本登记提交只包含文档，不修改候选分支、个人回签版本或 main。请 A/B 按实际原件复核并登记；tomlc99 正式 JSON、原字节及规范化双摘要、候选 Dockerfile 确认后单独补验；最终发布由组内协调。
