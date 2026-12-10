# WCL v6 投稿前 CPU 定稿复验

**验收状态**　全部实验已计算。实飞 L7 的 120/760 行 CPU 重建结果未通过原归档复现，最大交付差 95,020,696.764 bit，最大可发时段失准率差 0.061454 个百分点。其余 14 个实飞方法的 10,640 行与原账本一致。

归档基点 `37dba1c`。一次付费定位后，预测指向计划按时隙更新指向角。几何超期按签发前缀计，链路失准按时长计，净交付采用冻结的 CQI/BLER 和业务模型。

## 1　同预算固定部署

三个方法各评估 12 个预定义倍率、4 个开发种子和 2 个场景，共 288 个闭环。两场景等权的 1.5% 配置原样迁移至实飞；另在 M8 单独选取 ≤1% 配置。区间为固定种子 12072026 的 4,000 次聚类配对重采样。各航次先汇总至采集日，各日等权。完整开发世界、候选与选择见 [开发审计](dev_selection_audit.json)。

| deployment | method | alpha | scale | risk_pct | net_mbps |
| --- | --- | --- | --- | --- | --- |
| both_1p5 | L0 | 0.05 | 0.9 | 1.1675 | 631.1924 |
| both_1p5 | L5_Direct | 0.05 | 0.6 | 0.934 | 638.8769 |
| both_1p5 | L5_CQR | 0.05 | 0.8 | 1.3854 | 625.1177 |
| M8_1p0 | L0 | 0.05 | 0.8 | 0.5293 | 587.1847 |
| M8_1p0 | L5_Direct | 0.05 | 0.5 | 0.3425 | 573.1252 |
| M8_1p0 | L5_CQR | 0.05 | 0.7 | 0.7472 | 564.8264 |

### 12 个新母种子

849 笔、650 Mbps，P95 延迟为 L0 9.503 ms、Direct 10.46 ms、CQR 10.48 ms；过渡期旧计划沿原期限生效。所有值为固定配置实测均值。

1.5% 开发目标下，P95 账本中 L0 在 R16 比两棵树交付更少；在 M8 高于 CQR、低于 Direct。三臂在 M8 的盲测几何超期率均超过开发筛选上限。M8 单独用 1% 目标冻结配置后，L0 同时超过两棵树的交付量。具体风险、差值和置信区间如下。

| deployment | scene | ledger | method | risk_pct | effective_s | load_650_mbps | permitted_window_unlock_pct | active_tx_unlock_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| M8_1p0 | M8 | cpu_p95_delay | L0 | 0.9029 | 1.2497 | 566.0076 | 0.1302 | 0.1354 |
| M8_1p0 | M8 | cpu_p95_delay | L5_CQR | 1.0274 | 1.2323 | 539.154 | 0.2342 | 0.2385 |
| M8_1p0 | M8 | cpu_p95_delay | L5_Direct | 0.4255 | 1.194 | 551.0156 | 0.0551 | 0.0545 |
| M8_1p0 | M8 | zero_delay | L0 | 0.9029 | 1.2497 | 569.3145 | 0.129 | 0.1345 |
| M8_1p0 | M8 | zero_delay | L5_CQR | 1.0274 | 1.2323 | 542.4322 | 0.2321 | 0.2368 |
| M8_1p0 | M8 | zero_delay | L5_Direct | 0.4255 | 1.194 | 555.1672 | 0.0545 | 0.054 |
| both_1p5 | M8 | cpu_p95_delay | L0 | 1.6501 | 1.3911 | 601.9137 | 0.2531 | 0.2605 |
| both_1p5 | M8 | cpu_p95_delay | L5_CQR | 2.1067 | 1.3784 | 577.1096 | 0.5187 | 0.5161 |
| both_1p5 | M8 | cpu_p95_delay | L5_Direct | 1.7435 | 1.4279 | 617.1003 | 0.2399 | 0.2398 |
| both_1p5 | M8 | zero_delay | L0 | 1.6501 | 1.3911 | 604.4289 | 0.2512 | 0.2581 |
| both_1p5 | M8 | zero_delay | L5_CQR | 2.1067 | 1.3784 | 580.125 | 0.5143 | 0.51 |
| both_1p5 | M8 | zero_delay | L5_Direct | 1.7435 | 1.4279 | 619.691 | 0.2381 | 0.236 |
| both_1p5 | R16 | cpu_p95_delay | L0 | 0.9548 | 1.6259 | 629.5268 | 0.1462 | 0.1515 |
| both_1p5 | R16 | cpu_p95_delay | L5_CQR | 1.9614 | 1.8557 | 636.6988 | 0.4119 | 0.4129 |
| both_1p5 | R16 | cpu_p95_delay | L5_Direct | 1.4633 | 1.69 | 643.7629 | 0.1557 | 0.1572 |
| both_1p5 | R16 | zero_delay | L0 | 0.9548 | 1.6259 | 630.5688 | 0.1453 | 0.1494 |
| both_1p5 | R16 | zero_delay | L5_CQR | 1.9614 | 1.8557 | 637.3892 | 0.4095 | 0.4115 |
| both_1p5 | R16 | zero_delay | L5_Direct | 1.4633 | 1.69 | 644.2496 | 0.1547 | 0.1556 |

吞吐差方向为 L0 减对手。负值表示对手交付更多，跨零区间保留。五项指标的绝对值与差值区间见 [盲测表](blind_fixed_deployment.csv)。

| deployment | scene | ledger | method | L0_minus_arm | L0_minus_arm_lo95 | L0_minus_arm_hi95 |
| --- | --- | --- | --- | --- | --- | --- |
| M8_1p0 | M8 | cpu_p95_delay | L5_CQR | 26.8536 | 21.6025 | 32.1297 |
| M8_1p0 | M8 | cpu_p95_delay | L5_Direct | 14.9921 | 6.8689 | 22.4452 |
| M8_1p0 | M8 | zero_delay | L5_CQR | 26.8823 | 21.6646 | 32.1726 |
| M8_1p0 | M8 | zero_delay | L5_Direct | 14.1473 | 5.7994 | 21.6929 |
| both_1p5 | M8 | cpu_p95_delay | L5_CQR | 24.8041 | 19.2262 | 30.7166 |
| both_1p5 | M8 | cpu_p95_delay | L5_Direct | -15.1866 | -24.8029 | -6.7897 |
| both_1p5 | M8 | zero_delay | L5_CQR | 24.3039 | 18.8127 | 30.079 |
| both_1p5 | M8 | zero_delay | L5_Direct | -15.2621 | -24.6998 | -7.0282 |
| both_1p5 | R16 | cpu_p95_delay | L5_CQR | -7.1719 | -10.8878 | -3.4679 |
| both_1p5 | R16 | cpu_p95_delay | L5_Direct | -14.236 | -22.2905 | -7.0823 |
| both_1p5 | R16 | zero_delay | L5_CQR | -6.8205 | -10.6219 | -3.2684 |
| both_1p5 | R16 | zero_delay | L5_Direct | -13.6809 | -21.5779 | -6.6959 |

### 跨域风险

1.5% 为开发配置的筛选约束。以过往日期历史为外库时，L0 在 AMOVFLY 的日均风险低于该值，在 IDF 双圈主队列超过该值。户外实测按对应航迹库协议单列；IDF 双圈主队列与全部 18 日志分列。

| scene | protocol | method | risk_pct | effective_s |
| --- | --- | --- | --- | --- |
| AMOVFLY | past_days_only | L0 | 0.2471 | 0.6339 |
| AMOVFLY | past_days_only | L5_CQR | 1.7508 | 0.9666 |
| AMOVFLY | past_days_only | L5_Direct | 3.1816 | 1.0618 |
| AMOVFLY | past_days_other_uav | L0 | 0.2991 | 0.6013 |
| AMOVFLY | past_days_other_uav | L5_CQR | 1.4446 | 0.8824 |
| AMOVFLY | past_days_other_uav | L5_Direct | 2.7996 | 1.0238 |
| IDF_DS_18_logs | past_days_only | L0 | 1.9186 | 2.5793 |
| IDF_DS_18_logs | past_days_only | L5_CQR | 1.8504 | 2.3612 |
| IDF_DS_18_logs | past_days_only | L5_Direct | 2.4349 | 1.996 |
| IDF_DS_8_days | past_days_only | L0 | 1.5815 | 2.6109 |
| IDF_DS_8_days | past_days_only | L5_CQR | 1.3352 | 2.378 |
| IDF_DS_8_days | past_days_only | L5_Direct | 2.1895 | 2.0074 |

## 2　Zhang 移动波束适配版

60 个几何间隔细宽度与原网格取并集；全部重合宽度逐前缀复核。首笔沿用 Natural KF，第二笔用一阶角速度，第三笔起使用角加速度。表中秒数为上凸前沿在实测风险支持范围内的有效保持期。差值方向为 Zhang 减 T0。无支撑估计与无法给出有限秩界的区间端点留空。

| scene | protocol | method | target_pct | mean | arm_minus_main | delta_lo95 | delta_hi95 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AMOVFLY | past_days_only | T3_2A | 1.5 | 0.525 | -0.4648 | -0.5796 | -0.3205 |
| AMOVFLY | past_days_only | T3_2B | 1.5 | 0.4492 | -0.5405 | -0.6792 | -0.3787 |
| AMOVFLY | past_days_other_uav | T3_2A | 1.5 | 0.5188 | -0.4261 | -0.5622 | -0.2559 |
| AMOVFLY | past_days_other_uav | T3_2B | 1.5 | 0.4492 | -0.4957 | -0.6482 | -0.3135 |
| IDF_DS_18_logs | past_days_only | T3_2A | 1.5 | 1.7671 | -0.5845 | -0.7869 | -0.3947 |
| IDF_DS_18_logs | past_days_only | T3_2B | 1.5 | 1.7592 | -0.5924 | -0.7792 | -0.404 |
| IDF_DS_18_logs | sim_bank | T3_2A | 1.5 | 1.7997 | -0.5921 | -0.7071 | -0.4918 |
| IDF_DS_18_logs | sim_bank | T3_2B | 1.5 | 1.7592 | -0.6325 | -0.7469 | -0.4478 |
| IDF_DS_8_days | past_days_only | T3_2A | 1.5 | 1.7986 | -0.7098 | -1.0271 | -0.4646 |
| IDF_DS_8_days | past_days_only | T3_2B | 1.5 | 1.7507 | -0.7576 | -1.0319 | -0.4871 |
| IDF_DS_8_days | sim_bank | T3_2A | 1.5 | 1.8539 | -0.6603 | -0.8643 | -0.5043 |
| IDF_DS_8_days | sim_bank | T3_2B | 1.5 | 1.7507 | -0.7634 | -0.9175 | -0.559 |
| M8 | sim_bank | T3_2A | 1.5 | 0.4212 | -0.8691 | -0.9425 | -0.7997 |
| M8 | sim_bank | T3_2B | 1.5 | 0.4165 | -0.8738 | -0.9479 | -0.8043 |
| R16 | sim_bank | T3_2A | 1.5 | 0.492 | -1.0742 | -1.1531 | -0.9987 |
| R16 | sim_bank | T3_2B | 1.5 | 0.4838 | -1.0824 | -1.1601 | -1.0106 |

四档目标和逐 order 结果、Bootstrap 可用比例见 [全体表](zhang_fine_equal_risk.csv) 和 [分层表](zhang_fine_by_order.csv)。

## 3　双分母与共享时隙

可发分母覆盖所有获准时段。实际承载分母按队列需求与区间容量计算占用比例。速率为零但有积压数据的可发区间全计；提前清空的区间只计有数据的部分。该量对应冻结流体业务账本里的有效承载时长。归档本身没有单包 PHY 发射尝试记录。

盲测 216 行，原名义延迟 2016 行，实飞双账本 22800 行。在同一签发计划上，与原累计服务公式的最大交付误差为 0 bit。原 E3B 只保存了 L7 汇总，CPU BF16 重建的 120/760 个协议×航次×间隔账本未同时通过原交付量和可发失准率复核。L7 共享时隙数值作为 CPU 重建敏感性结果单列。详见 [守恒与归档误差](queue_conservation_audit.json)。

每段从第一个量子开始每 16 个冻结 TDMA 量子分配一个给该机，保留原 20 ms 信道积分值并精确切开共享边界。满缓冲吞吐采用全部可服务容量；业务账本连续注入 40.625 Mbps，带队列跨覆盖段结转。effective_duty_pct 按覆盖墙钟时间计算。以下为满缓冲 Mbps，差值为各臂减 L0。全体方案、加载业务与失准率见 [共享时隙表](real_link_shared_slot.csv)。

满缓冲配对差按场景、协议、间隔与确定性方法统计，52 项的 95% 区间完全高于 L0，32 项完全低于 L0，20 项包含零。完整 CSV 保留全部区间。

| scene | protocol | cadence_s | method | mean | arm_minus_main | delta_lo95 | delta_hi95 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AMOVFLY | past_days_only | 3.4 | L0 | 23.4211 | 0 | 0 | 0 |
| AMOVFLY | past_days_only | 3.4 | L5_CQR | 39.6277 | 16.2066 | 13.5209 | 19.2504 |
| AMOVFLY | past_days_only | 3.4 | L5_Direct | 57.3259 | 33.9049 | 32.5838 | 35.3075 |
| AMOVFLY | past_days_only | 3.4 | L7 | 10.8909 | -12.5302 | -14.3655 | -10.3111 |
| AMOVFLY | past_days_only | 6.7 | L0 | 4.9234 | 0 | 0 | 0 |
| AMOVFLY | past_days_only | 6.7 | L5_CQR | 10.0538 | 5.1304 | 4.6043 | 5.7177 |
| AMOVFLY | past_days_only | 6.7 | L5_Direct | 20.2343 | 15.3109 | 15.0738 | 15.5502 |
| AMOVFLY | past_days_only | 6.7 | L7 | 5.2029 | 0.2795 | 0.0431 | 0.516 |
| AMOVFLY | past_days_other_uav | 3.4 | L0 | 22.1944 | 0 | 0 | 0 |
| AMOVFLY | past_days_other_uav | 3.4 | L5_CQR | 36.2592 | 14.0648 | 11.3371 | 17.1147 |
| AMOVFLY | past_days_other_uav | 3.4 | L5_Direct | 55.4239 | 33.2295 | 31.9734 | 34.4832 |
| AMOVFLY | past_days_other_uav | 3.4 | L7 | 10.8909 | -11.3035 | -13.038 | -9.2776 |
| AMOVFLY | past_days_other_uav | 6.7 | L0 | 4.9234 | 0 | 0 | 0 |
| AMOVFLY | past_days_other_uav | 6.7 | L5_CQR | 10.0538 | 5.1304 | 4.6043 | 5.7177 |
| AMOVFLY | past_days_other_uav | 6.7 | L5_Direct | 20.2343 | 15.3109 | 15.0738 | 15.5502 |
| AMOVFLY | past_days_other_uav | 6.7 | L7 | 5.2029 | 0.2795 | 0.0431 | 0.516 |
| IDF_DS_18_logs | past_days_only | 3.4 | L0 | 64.2188 | 0 | 0 | 0 |
| IDF_DS_18_logs | past_days_only | 3.4 | L5_CQR | 70.9043 | 6.6855 | 4.7639 | 9.7413 |
| IDF_DS_18_logs | past_days_only | 3.4 | L5_Direct | 77.779 | 13.5601 | 11.3577 | 17.659 |
| IDF_DS_18_logs | past_days_only | 3.4 | L7 | 40.5617 | -23.6571 | -27.8067 | -16.0299 |
| IDF_DS_18_logs | past_days_only | 6.7 | L0 | 17.3362 | 0 | 0 | 0 |
| IDF_DS_18_logs | past_days_only | 6.7 | L5_CQR | 26.2451 | 8.9089 | 8.6279 | 9.1831 |
| IDF_DS_18_logs | past_days_only | 6.7 | L5_Direct | 32.2098 | 14.8736 | 14.6379 | 15.153 |
| IDF_DS_18_logs | past_days_only | 6.7 | L7 | 18.7861 | 1.4499 | 1.3329 | 1.6124 |
| IDF_DS_8_days | past_days_only | 3.4 | L0 | 64.2543 | 0 | 0 | 0 |
| IDF_DS_8_days | past_days_only | 3.4 | L5_CQR | 70.7437 | 6.4894 | 4.5068 | 9.6561 |
| IDF_DS_8_days | past_days_only | 3.4 | L5_Direct | 77.5422 | 13.2879 | 10.858 | 17.5187 |
| IDF_DS_8_days | past_days_only | 3.4 | L7 | 40.3305 | -23.9238 | -28.2575 | -16.1658 |
| IDF_DS_8_days | past_days_only | 6.7 | L0 | 17.264 | 0 | 0 | 0 |
| IDF_DS_8_days | past_days_only | 6.7 | L5_CQR | 26.1461 | 8.8822 | 8.5708 | 9.293 |
| IDF_DS_8_days | past_days_only | 6.7 | L5_Direct | 32.0508 | 14.7868 | 14.4181 | 15.3114 |
| IDF_DS_8_days | past_days_only | 6.7 | L7 | 18.7073 | 1.4434 | 1.1433 | 1.7528 |

![共享时隙链路净吞吐](real_link_shared_slot.png)

## 4　M8 的 1% 工作点

新增 5 个配置各测 48 个母种子，共 240 个闭环。与冻结网格合并后按配置对种子取均值。第一行对应可部署的单一配置；第二行是在 1% 风险处的上凸前沿插值。

| row_type | alpha | scale | risk_pct | net_mbps |
| --- | --- | --- | --- | --- |
| best_single_le_1pct | 0.02 | 0.95 | 0.8147 | 575.4598 |
| interpolated_upper_hull_1pct | — | — | 1 | 585.0031 |

归档验签为 49/49、128/128；逐个比对 4641 个既有 CSV、CSV.GZ 与 REPORT.md 的 Git blob。见 [开始验签](hashes/before.log) 和 [结束验签](hashes/after.log)。
