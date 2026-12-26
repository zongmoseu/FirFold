# 怎么知道导出的滤波器真的算对了

[回到首页](../README.md) · [可运行的默认电路](../example/) · [实现记录](../evidence/implementation.json)

## 先看一次实际失败

在 65 抽头的早期实现中，RAM 的 A 端用 `accept ? wr : left` 选择写地址或读地址。RTL 测试全部通过，静态时序也通过了。用相同的输入跑 Vivado 2019.2 导出的布线后功能网表时，第二个输出就错了。以测试台开始驱动时钟的第一拍为 0，关键的几拍如下。

| 拍号 | 该拍接收的输入，十六进制 | 应取走的结果，十六进制 | 旧网表 | 修正后 |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 4d9a | 无 | 无 | 无 |
| 42 | 366b | 0000 | 0000 | 0000 |
| 80 | 2eb7 | fffe | 0000 | fffe |

这个错误可以手算。首个输入是 19866，第一、二个系数分别是 0 和 −1，第二个结果就是 `−19866 / 8192` 舍入为 **−2**。该次实现的 RAM 地址线仅接了 `left`，写入时没有选择 `wr`。最后一组样本对读完后，`left` 停留在之前的读地址。

现在的 [RTL 模板](../firfold/rtl.v.in) 在完成计算的边沿提前将 `left` 停到下次写地址。复位时两个指针同为 0。等待期间指针不动，写入之后的第一拍从同一地址读回最新样本。整个端口只需一组地址线。

测试也改过。仅监视四位 LED 时，错误要到第 538 拍才出现，且当时的仿真运行仍打印了结束标志。现在同时检查接口和 LED，遇到错误立即退出，驱动程序要求退出码正常、有通过标志且无错误标志。把旧网表交给新驱动程序会在第 80 拍失败。仓库不包含厂商网表，[回归测试](../tests/test_fixture.py) 通过故意改坏这一拍的参考值复现检查路径。

## 设计和边界

- 设计调用 SciPy 的 [kaiserord](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.kaiserord.html) 估计长度和窗参数，在较严格的通带或阻带要求上留 4 dB 余量。用 [firwin](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.firwin.html) 在过渡带中点设计奇数长度的对称低通。
- 自动模式从估计值向上取奇数开始，每次加两个抽头，最多多试 24 个，上限 255。每个长度按 8 至 18 位扫描，返回首个满足频响和吞吐预算的配置。可指定其中一项。搜索范围有限，结果不保证为全局最小。
- 量化后严格保持左右对称与直流增益 1。给定系数位宽 C，目标和为 `2^(C−1)`。中心抽头尝试相邻的可用偶数值，左右成对的抽头按小数余量从大到小补齐，选择平方误差较小的可行结果。
- 对量化系数用 [freqz](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.freqz.html) 检查含奈奎斯特频点的 32,769 点网格，再加入精确通带和阻带边缘。通带指标取最大和最小幅度比的 dB 值，阻带指标取最大幅度的负 dB 值。默认样例另用 262,145 点复核。离散频率网格不能证明连续频段的极值，严格设计需额外留余量。
- 输入为有符号 S 位，每对相加用 S+1 位。累加器由 `sum(abs(q)) × 2^(S−1) + 2^(C−2)` 的上界确定，并且至少容纳完整乘积。舍入到最近整数，恰好半个单位时向远离零方向舍入，最后做有符号饱和。复位后用有效历史计数屏蔽旧 RAM 内容。
- 参数范围为采样率 1 kHz 至 1 MHz、整数通带和阻带边界满足 `0 < pass < stop < rate/2`、阻带 20 至 120 dB、通带波动 0.0001 至 3 dB、时钟 1 kHz 至 1 GHz、采样 8 至 24 位、系数 8 至 18 位、奇数抽头 3 至 255。时钟预算只比较每秒所需周期数和配置频率。此处允许输入的上限不代表器件能达到相应频率。
- 默认测得通带波动 0.01196820 dB，阻带衰减 60.35877230 dB。系数绝对值和大于有符号单位增益时，某些突变输入可能削顶，不能用直流增益推断所有输入的输出范围。

## 运行回归

在仓库根目录安装 [Python 依赖](../requirements.txt)。测试过 Python 3.12 和 3.14，Icarus 14.0 开发版，Yosys 0.66+115（5d7486115），Node 24.14 和 Vivado 2019.2。按需安装工具即可。

```sh
python -m unittest discover -s tests
python tests/sweep.py
python tests/crosscheck.py
```

第一条在 Icarus 和 vvp 可用时执行 15 项，否则跳过 4 项涉及 RTL 的测试。包括 127 种奇数长度的直流增益、定点边界、独立有理数复算、故意损坏的参考值、复位及输出等待。测试重新生成两个实现的输入和预期接口轨迹，检查其哈希。不会调用 Vivado。

第二条用 Icarus 重跑 [12 组参数](../evidence/matrix.json)。直接整数卷积给出期望值，与 RTL 的循环存储和乘法调度分离。复位覆盖乘累加进行中和输出堵塞两种情况，检查阻塞时数据稳定、延迟、连续吞吐和排空后不多发。记录中 `full_rate` 为与上一次输入恰好相隔最短间隔的接收次数。

第三条还需要 Node。比对 2,805 种界面组合的 RTL、测试台和 CSV，逐字节检查 Python 和浏览器逻辑的生成结果，并复核 165 个量化频响。浏览器和 Python 使用不同的随机向量序列，两套数据分别在 Icarus 中检查。

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/web.py --save browser_examples
python -m firfold simulate browser_examples/0
python -m firfold simulate browser_examples/1
python -m firfold simulate browser_examples/2
python -m firfold demo --out local_copy.html
```

可通过环境变量 `BROWSER_CHANNEL=chrome` 使用已安装的 Chrome。测试会静音并禁止页面联网。三个实际下载的配置共核对 6,588 个输出。默认试听 WAV 与联合仿真结果逐字节相同。

## 复现音频

准备单独一份可信的 [SynthLab 源码](https://github.com/zongmoseu/SynthLab/tree/fe7b8163fa57f700ee80738758c13b28dffe4fcd)。下面的程序只读外部源码，复制所需文件到临时目录，不连接串口或 FPGA。

```sh
python integrations/synthlab/run.py ../SynthLab audio_run
```

[时钟和握手测试台](../integrations/synthlab/chain.v) 用 50 MHz 时钟产生 48 kHz 采样节拍。25,000,138 个时钟周期内接收和输出各 24,000 个样本，输出绝对峰值 16,402，削顶 0 次。结果及所用文件的哈希保存在[音频记录](../evidence/synthlab/summary.json)。本次数据来自数字仿真，没有测量实际模拟音频链路、端到端延迟或噪声。

## 用开源工具检查综合

进入示例目录运行，建议在单独副本中操作。第一条生成 7 系列映射并进行结构检查。默认例子映射为 1 个 DSP48E1 和 1 个 RAMB18E1，估算 110 个逻辑单元。Yosys 的存储器映射会提示若干端口调整宽度。后续命令走独立的通用门级综合路径，用 Icarus 再验证 2,226 个输出、77 次削顶和 1,102 拍等待。通用门级仿真比 RTL 慢。

```sh
cd example
yosys -s ../tools/xc7.ys
yosys -p "read_verilog firfold.v; synth -top firfold; check -assert; write_verilog -noattr gates.v"
iverilog -g2012 -s tb_fir -o check gates.v tb_fir.sv
vvp -n check
```

## Vivado 实现与 XSim

[测试顶层](../tools/harness.v) 内部有寄存的伪随机数据源、带反压的接收端和输出签名。约束只豁免外部可见的四个 LED 引脚，输入到计算、握手和结果到签名的同步路径都参与计时。早期尝试在裸模块边界使用虚拟 I/O 做时序检查时出现过 −0.409 ns 的保持余量，下面报告的是最终完整测试顶层的布线结果。实际集成时应检查自己的时钟、板卡、跨时钟域和 I/O 约束。

| 抽头 / 采样 / 系数 | 滤波器 LUT / FF | 顶层合计 LUT / FF | 滤波器 DSP / RAM | 布线完成 | 建立 / 保持余量 | DRC 违规 |
| --- | --- | --- | --- | --- | --- | --- |
| 65 / 16 / 14 | 143 / 64 | 154 / 122 | 1 / RAMB18E1 × 1 | 287 / 287 | 13.741 / 0.115 ns | 0 |
| 255 / 24 / 18 | 195 / 84 | 206 / 157 | 1 / RAMB36E1 × 1 | 392 / 392 | 13.620 / 0.070 ns | 0 |

在配置好 Vivado 和 Python 环境的 PowerShell 中，从仓库根目录运行。使用新的工作目录。若安装环境没有设置 `XILINX_VIVADO`，传入 Vivado 安装目录。工具只实施和仿真，无编程或写 Flash 命令。

```powershell
python -m firfold design --sample 24 --taps 255 --coeff 18 --out max_filter
New-Item -ItemType Directory -Path build16,build24
Push-Location build16
vivado -mode batch -source ../tools/vivado.tcl -tclargs ../example/firfold.v 16
../tools/postroute.ps1 -VivadoHome $env:XILINX_VIVADO
Pop-Location
Push-Location build24
vivado -mode batch -source ../tools/vivado.tcl -tclargs ../max_filter/firfold.v 24
../tools/postroute.ps1 -VivadoHome $env:XILINX_VIVADO -Design ../max_filter/design.json
Pop-Location
```

通过条件为时序满足、检查报告无布线错误和 DRC 违规，且 XSim 输出 `SIGNATURE_PASS cycles=100000` 且没有不匹配。网表为 `write_verilog -mode funcsim` 导出的布线后功能模型，无 SDF 时延反标。脚本依赖测试顶层的一组信号名，新版本工具若重命名这些信号需要调整检查器。

| 版本 | 检查拍数 | 已接收输入 | 已取走输出 | 下游阻塞拍数 |
| --- | ---: | ---: | ---: | ---: |
| 默认 | 100,000 | 2,610 | 2,609 | 853 |
| 255 抽头 | 100,000 | 751 | 750 | 237 |

两个版本在截止拍各有一个样本仍在进行中。每拍用 [独立时序模型](../tools/signature.py) 检查复位后的握手、有效输入、全部有效输出位、削顶标志，以及更新后的 LED。RTL 回归另有完全排空检查。计时约束、离散频响检查和有限样本仿真各自覆盖不同条件，不能推导出对所有输入的形式化正确性。
