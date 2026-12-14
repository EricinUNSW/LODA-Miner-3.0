# Σ LODA-Miner 3.2.0

## 从 3.1.1 一次性整理目录

在旧安装的同级目录执行下列命令。将 old 改成实际在用的目录。目标必须为全新目录，同一文件系统。确保有足够空间容纳编译文件和数据库副本。旧版可继续搜索，部署会在测试和迁移预演后停止旧进程并切换。

```bash
old="$PWD/LODA-Miner-3.0-f16687996f80"
git clone --reference-if-able "$old" --dissociate https://github.com/EricinUNSW/LODA-Miner-3.0.git LODA-Miner-Current &&
cd LODA-Miner-Current &&
./deploy.sh "$old" --consolidate
```

快照迁入 snapshot，识别到的旧版目录整体移入 backups/legacy，不释放这些备份占用的空间。遇到运行中的其他实例或更新的断点会阻止归并。只迁移指定实例的数据库，不合并多条搜索历史。保留备份供回滚使用。后端沿用 config.json，临时 --gpu 不继承。

## 日常使用

在 LODA-Miner-Current 内执行 ./update.sh 拉取 main 增量，也可指定完整提交 SHA。请保持受跟踪文件干净。临时工作树共享 Git 对象，按依赖变化决定是否重编译。最近三份升级备份留在本地。./rollback.sh 用于回到上一版和对应数据，回滚前请注意新产生的成果不会自动合入旧数据库。

手动执行 ./sync-findings.sh 从 EricinUNSW/loda-miner-findings 取回程序，已有缓存可加 --cached。只对支持的定义做独立计算和原生复验，按来源展示专项对照。用 ./report.sh 打开图鉴。日常搜索不需要联网。

资源或超时受限候选可分级复验，整数溢出不能靠增加时间解决。演化搜索尝试删除无效写入、迁移已验证程序中的简化模式，并从特定反例构造修复候选。所有候选仍需经过验证。旧版本说明中的分目录升级方式仅供历史参考。

## 收藏与基础用法

升级在副本逐条重放 results 中保存的原生扩展测试，检查步数与长度。重放失败进入待核，原始记录仍保留。按上次审核过的程序 SHA-256 匹配两项专项收藏，再用独立定义重算；通过后保存到 curated。两种证据分别统计，均不构成全域证明。A365164 在更大输入有原生溢出。没有修改数学判据或把参考分歧自动认定为正确。

同编号只优先展示最新通过项。无快照参考，或至少短两条且初筛步数至少减少四分之一的实现按规则优先。简单死写入单列，旧版、被拒与未认证项默认折叠。输入编号检索已保留的成果和审核队列，每页 12 项。停止搜索后可用 `python3 collection.py && ./report.sh` 重新执行全量复核。原始结果在数据库和导出目录内保留。

本地整数数列程序搜索和复验。以 [2.0 运行基线](https://github.com/EricinUNSW/LODA-Miner-Engine/tree/c7de9419c6c19012e3c5c5097200212e3e869436) 为起点，保留原生 loda-cpp 内核。默认双 CPU 搜索进程、独立单进程鉴定、离线、不外发候选。有限匹配不证明全域正确。

[中文部署与维护](README.zh-CN.md) · [验收记录](TEST-REPORT.md) · [依赖及许可](DEPENDENCIES.md)

## 从运行中的 2.0 迁移

在旧版旁边新建检出目录。需要 Git、Bash、Python 3.10+、GNU Make、支持 C++17 的 g++、curl 和 zlib 开发库、util-linux。保留旧目录及其 snapshot，预留至少几 GB 空间。

~~~bash
cd ~/ComputationalLab
git clone https://github.com/EricinUNSW/LODA-Miner-3.0.git
cd LODA-Miner-3.0
./deploy.sh ../LODA-Miner-2.0
./report.sh
~~~

只在全新目录运行 deploy.sh。先完成编译、回归和在线备份演练，再自动停止旧版，复制最终断点，启动 3.0，并等待新工单提交。2.0 数据库留在原处。3.0 直接引用旧版快照，不要移动或删除。切换失败时检查两端 status.sh 和 run/search.log。若需要回旧版，在本目录运行 ./rollback.sh。3.0 的增量仍在本目录，回滚不会反向合并。

## 从空目录初始化

没有旧版时依次运行 ./install.sh、./test.sh、./init-data.sh 和 ./start.sh。初始化数据需要联网及足够磁盘空间。GPU 另行选择。不要在同一个目录混用两种安装方式。
