# Σ LODA-Miner 3.1

## 3.1 收藏与升级

3.0 用户在原检出目录执行 `./update.sh 完整提交SHA` 一次。从 3.1 开始，在当前使用的新目录执行 `./update.sh` 即可按 main 的最新提交升级，也可指定 SHA。未提交的源码改动会阻止升级。进入脚本最后打印的新目录，保留之前的目录以便回滚。若桌面入口已安装，升级后重新指向新目录。启动沿用 config.json 中的后端，命令行临时选项不继承。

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
