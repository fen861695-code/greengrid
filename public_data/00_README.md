# public_data —— GreenGrid 公开数据集本地缓存

> 下载日期：2026-09-06。用途：第二批改造（联合预测、日前优化、碳账单、任务回放）的**算法开发与验证**。
> 重要口径：这些是**公开数据，不是世纪互联实测数据**，页面双模式徽标中应标为"公开数据"，与企业真实数据区分；国外市场数据只用于算法验证，不对标国内收益结论。

## 目录与清单

### weather/ —— 乌兰察布风光气象（对应"源网荷储/联合预测"，坐标 41.02N,113.11E，即世纪互联乌兰察布零碳智算中心所在地）

| 文件 | 内容 | 来源 |
| --- | --- | --- |
| ulanqab_2025_hourly_archive.csv / .json | 2025 全年 8760 小时：气温、短波辐照 W/m²、10m/100m 风速、阵风 | Open-Meteo Historical Archive（ERA5/Meteosat 再分析），免费免 Key，CC BY 4.0 |
| ulanqab_2023 / 2024_hourly_archive.csv / .json | 乌兰察布 2023（8760h）、2024（闰年 8784h）全年逐时，列结构同 2025，零缺失；用于**预测模型跨年稳健性验证**（绿电占比年均 0.334/0.341/0.350，波动仅 ±0.008） | 同上，2026-09-07 补 |
| horinger_2025_hourly_archive.csv / .json | 和林格尔枢纽（40.411N,111.671E，第二园区）2025 全年 8760h；用于**多园区空间对比**（绿电占比年均 0.365，略高于乌兰察布） | 同上，2026-09-07 补 |
| ulanqab_14d_forecast.json | 未来 14 天逐小时预测（下载时点） | Open-Meteo Forecast API |

加载器：`public_data.archive_timeseries(site="ulanqab"|"horinger", year=2023..2025)`，默认乌兰察布 2025（向后兼容）；园区/年份注册表见 `WEATHER_SITES`。

用法：辐照→光伏出力、风速→风电出力（按装机容量和功率曲线换算），做"明天 96 点绿电预测"基线模型。接口模板：`https://archive-api.open-meteo.com/v1/archive?latitude=..&longitude=..&start_date=..&hourly=..`，可自部署到企业内网。

### prices/ —— 真实日前电价（国内现货为主，德国仅极端场景对照）

| 文件 | 内容 | 来源 |
| --- | --- | --- |
| **shandong_spot_price_15min.csv（国内·默认）** | **山东电力现货市场 2024-01-01~2026-01-14 共 745 天、71520 行（15 分钟级）；日前价格逐小时 24 点/天（736 天完整，元/MWh，价格下限 -100），实时价格 96 点/天近完整；含直调负荷/风光预测与实际、节假日标记共 21 列** | 国网山东电力现货平台（pmos.sd.sgcc.com.cn）省级聚合公开运行数据，经开源仓库 ronaldowzy/price_forecast 汇总（2026-09-10 录入） |
| energy_charts_DE-LU_dayahead_price_2025.json | 德国/卢森堡 2025 全年日前电价 15387 点，单位 EUR/MWh，含真实负电价（-250.32）与尖峰（583.4） | Fraunhofer ISE Energy-Charts 公开 API，免费免 Key |
| 蒙西工商业代理购电电价表_2026年4月.pdf | 蒙西分时峰谷代理购电表（内发改价费字〔2023〕1630号） | 内蒙古发改委官方文件 |

用法（重要）：**国内日前优化默认用山东真实现货曲线**——加载器 `public_data.shandong_dayahead_day(date)` 返回 24 点日前价（元/MWh 与元/kWh），午间光伏大发常现负价、晚高峰高价，形态就是国内"鸭子曲线"；端点 GET/POST `public-data/shandong-spot[-apply]`。山东是省级公开聚合曲线、非企业结算账单，企业实际收益仍以其市场主体账户结算为准。德国数据只用于验证优化器对极端负价/尖峰的处理，**不要用德国价格对评委表述国内收益**。其余省份 96 点明细需市场主体账户或解析各省现货日报图文。

### workload/ —— 真实算力任务轨迹（对应任务三分类/日前优化的"真实任务回放"）

| 文件 | 内容 | 来源 |
| --- | --- | --- |
| Alibaba_CPU_Data_Hourly_1/2.csv | 阿里生产集群逐小时 CPU 负载率（SustainDC 提取版） | Alibaba Cluster Trace 2017，SustainDC(DCRL-Green) 整理 |
| GoogleCluster_CPU_Data_Hourly_1.csv | Google Borg 集群逐小时 CPU 负载率 | Google Cluster Data 2011，SustainDC 整理 |
| alibaba_gpu2020_pai_*.header | 阿里 PAI GPU 集群 2020 轨迹（6500+ GPU、两个月）的表头定义：job/task/instance/machine_spec | github.com/alibaba/clusterdata（全量数据在其 OSS，GB 级，需要时按 download_data.sh 拉取） |

用法：用真实任务到达/时长/GPU 分布替换手工任务样例，回放验证 workload_model 四分类和 scheduler 时移策略；全量 GPU 轨迹（含任务提交/开始/完成时间、GPU 型号）需要时再下，不入库。

### carbon/ —— 碳强度与官方因子（对应碳信号、多租户碳账单）

| 文件 | 内容 | 来源 |
| --- | --- | --- |
| US_CA / ERCO_Texas / PJM / NYIS_carbon_intensity.csv | 美国 4 个电网 2022 全年逐小时：风/光/水/油/气/煤/核/其他发电结构 + 平均碳强度 gCO2/kWh | SustainDC，原始来自美国 EIA |
| 2024全国电力碳足迹因子_生态环境部.pdf | 2024 全国平均 0.5777 kgCO2e/kWh、燃煤 0.9240、燃气 0.4503 | 生态环境部+国家统计局+国家能源局 2025-10 发布 |
| china_grid_carbon_factors_2022.csv / .json | **国内**电力消费侧碳因子 40 条：全国 3 口径 + 7 区域（华北0.6776/东北0.5564/华东0.5617/华中0.5395/西北0.5857/南方0.3869/西南0.2268）+ 30 省级，单位 kgCO2/kWh，附完整溯源 | 生态环境部、国家统计局《关于发布2022年电力二氧化碳排放因子的公告》（公告2024年第33号，2024-12-26），2026-09-07 录入 |

用法：**多租户碳账单（第9项）默认用这套国内官方因子**——按机房所在省取省级值，无省级数据时回退区域值；`public_data.china_carbon_factors(level=, name=)` 读取，`carbon_factor_meta()` 给出处。美国逐小时序列仅用于验证"逐时碳感知调度"算法。项目已内置 ElectricityMaps 适配器，配免费 Key 即可获得实时碳强度。

### pue/ —— PUE 缺口的"最近似替代"（重点说明）

**结论：全球没有单机房 15 分钟级真实 PUE 公开数据集（商业机密），真实 PUE 只能世纪互联给。** 这里放三类替代材料：

| 文件 | 性质 | 局限 |
| --- | --- | --- |
| gcp_data_centers_pue.csv | Google 各云园区年度 PUE（1.08-1.11 量级） | 只有年度聚合值，没有时序 |
| epoch_ai_data_center_timelines.csv | Epoch AI 全球数据中心建设/IT 功率时序（非 PUE，用于规模与负荷量级参考） | 不含逐时 PUE |
| 数据中心能效专项监察工作手册_工信部.pdf | 官方 PUE 实测值计算表模板、计量要求 | 是**填报模板不是数据**——正好用来对齐向企业要数的字段口径 |
| 数据中心绿色设计白皮书_ODCC2023.pdf | 全国超大型/大型 DC 平均 PUE 统计（2022 年底 1.36/1.42，最优 1.02） | 行业聚合统计 |

PUE 算法开发路径：① 用上述年度/行业值做合理性区间；② 需要逐时 PUE 时序时，用 EnergyPlus 等机房热仿真生成（如 arXiv:2512.20161 的新加坡 DC 一年 10 分钟级 52560 样本仿真集，需要时再下）；③ **真实结论等企业 DCIM 导出**。

## 许可与合规

- Open-Meteo：CC BY 4.0（非商用免费 1 万次/天，可自部署，AGPLv3 服务端）
- Energy-Charts：公开免费，引用注明 Fraunhofer ISE
- Alibaba/Google cluster traces：各自开源许可（见原仓库 LICENSE，研究用途）
- SustainDC：MIT（见其仓库）
- 中国政府 PDF：公开文件，引用注明发布机构
- 本目录数据**不涉及任何客户/企业内部信息**，可随仓库保存；总体积约 6MB

## 后续待补（需要时）

1. 广东/蒙西现货日报批量解析（公开图文 → 96 点电价曲线）
2. 阿里 GPU 2020 全量轨迹（OSS，GB 级，建议只放样本不入库）
3. ~~西北区域电网 OM/BM 排放因子 PDF（CCER 平台）~~ 已用生态环境部 2022 区域/省级因子覆盖消费侧口径；CCER 的 OM/BM 属减排项目核算口径，需要时另补
4. EnergyPlus 仿真 PUE 时序（Zenodo）
5. 企业真实数据到位后放入 `private_data/`（已建议 gitignore，不入仓库）
6. 多园区继续补点（庆阳/贵安/韶关等东数西算枢纽）时，复用 `_fetch` 脚本按 WEATHER_SITES 结构扩展
