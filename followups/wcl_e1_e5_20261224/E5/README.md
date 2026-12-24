# E5 风险与吞吐量实验

在本机运行 `bash /data/E5_risk_throughput/status.sh` 查看进度。单实例入口 `bash /data/E5_risk_throughput/RUN_COMMANDS.sh` 使用文件锁，按日志标记恢复，缓存逐文件校验。若因回归或签名不一致停止，保留现场检查原因。进度中的 EDF 每批 5 个倍率。最终以 config/test_lock.json、六组图、报告及压缩包校验为准。

实验方案见 EXPERIMENT_PLAN.md。原仓库工作树 /data/FG-DRSM-272d561，原运行时 /data/coding/wcl_run03_192。输入摘要和版本见 config。原环境固定 CPU AVX2，24 核配额，48 GiB 内存。实飞并行 12，仿真 20。E1/E3 已有固定消融，历史校准失败，E4 两组权重不存在，未启动训练。档案模型、E2 航次预测与旧世界只读。旧 TUNE 缺少完整吞吐、期限和链路字段，作为一致性锚点。原始网络仿真仅用历史 849 固定点，实飞用完整训练网络全部倍率。

仿真采用原生 heads 和 ledger。EDF 对每个倍率重新闭环，full 为同一许可时段 rate × dt 之和除以 180 秒，loaded 为同一服务过程经队列后实际交付。BLER 是原模型预测值按发送或许可时间加权。OPEN 不定义链路吞吐。T_s、D_s、L_s、O_s、U_s 分别为有效时长、签发、寿命、过签、未用秒数。风险 R 和占比均为百分数。实飞 G_loaded、G_full 指共享，G_exclusive、G_exclusive_full 指独占。历史、开发、检查、新测试及探索性实飞分列。跨域只比较风险。

主分析取两场景 EDF 固定到达均值最大，风险门槛同时覆盖两场景两调度。服务目标采用两场景同时达到，最小化最差 EDF 风险。正式 TEST 只评价 CHECK 通过的任务及另列的冻结迁移点。actual risk、单侧上界和目标违反分列，不以失败推断对方胜出。bootstrap 采用 basic 区间，零事件及退化区间不确定；显著性为中心化双侧配对检验，四项 Holm，未获资格 p=1。图 4/5 空心点表示测试未满足全部条件。实飞仅描述，按日重建离散可行前沿，插值只在七臂共同支持内，有效重复少于 95% 不给区间。grid_intervals 的点排序不代表显著差异，next_grid 不得越过 support_max。脚本 selftest.py 仅使用隔离的临时控制流程夹具，不进入实验统计。
