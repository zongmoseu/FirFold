# FirFold

**同一个 65 抽头低通滤波器，系数从 13 位加到 14 位，能不能跨过 60 dB 这条线？** 用离线工作台拖动位宽，看频率响应、试听合成器，再把选中的定点实现导出为可综合的 Verilog 和可执行的测试。

[下载单文件工作台](https://github.com/zongmoseu/FirFold/releases/latest/download/FirFold.html) · [下载源码和示例](https://github.com/zongmoseu/FirFold/releases/latest/download/FirFold.zip) · [验证过程与局限](docs/validation.md) · [MIT](LICENSE)

![FirFold 的频响、系数位宽扫描和试听界面](docs/workbench.png)

## 先试两分钟

1. 下载 `FirFold.html`，用桌面浏览器打开。页面离线运行，无需开发板、服务器或 Python。
2. 保持「标准低通」和 65 个抽头，点击「系数精度扫描」中的 13 和 14。阻带衰减从 **56.83 dB** 变成 **60.36 dB**。再比较 16、17、18 位。由于不同抽头的量化误差会相互叠加，增加位宽不保证这个最差频点的指标单调改善。
3. 按「原声」和「滤波后」听同一段 [SynthLab](https://github.com/zongmoseu/SynthLab) 数字仿真音频。片段长 0.5 秒，每次循环试听 2 秒。WAV 按 16 位单声道导出，实际硬件端口宽度以左侧设置为准。
4. 从「仿真文件」分别保存 `firfold.v`、`tb_fir.sv` 和 `vectors.txt` 到同一个空目录。避免旧文件让浏览器在文件名末尾加编号。在这个目录用 [Icarus Verilog](https://github.com/steveicarus/iverilog) 运行以下命令。

```sh
iverilog -g2012 -s tb_fir -o sim firfold.v tb_fir.sv
vvp -n sim
```

看到 `FIR_CHECK_PASS` 和样本计数即完成逐样本检查。网页预置 3 组低通指标，每组提供 5 种长度、11 种系数位宽和 17 种采样位宽。若要自定频率，使用下方命令行。

## 从自己的指标生成电路

在源码根目录使用 Python 3.10 或更新版本。建议先建虚拟环境。基础依赖是 NumPy 和 SciPy。`--verify` 还需要 `iverilog` 与 `vvp` 在 PATH 中。以下命令使用不同的新目录，已有输出不会被覆盖。

```sh
python -m pip install -r requirements.txt
python -m firfold design --out first_filter --verify
python -m firfold design --rate 44100 --pass-hz 3500 --stop-hz 5400 --attenuation 57 --ripple 0.05 --out voice_filter --verify
python -m firfold simulate example
```

生成的 `report.html` 可以在本地改变精度和长度、另存新电路，试听用的是位于通带和阻带的两个测试音。另有自包含的 `firfold.v`、`coefficients.csv`、`design.json`、`tb_fir.sv` 和 `vectors.txt`。检验时只运行自己信任的 RTL 和测试台。

可以故意指定一组达不到要求的参数，观察「硬件按预期计算」和「滤波性能达标」这两项检查各自的结果。

```sh
python -m firfold design --taps 17 --coeff 8 --out short_filter --verify
```

这个例子逐样本比对通过，但阻带仅约 11.07 dB，命令以 `1` 退出。`design` 成功时退出码为 `0`。同时固定 `--taps` 和 `--coeff` 时，若实测频响或吞吐预算未达标，保留生成物并返回 `1`。输入错误、自动搜索失败或执行错误返回 `2`。`simulate` 仅核对电路行为。

## 接入 RTL

[默认电路](example/firfold.v) 接收 48 kHz 的有符号 16 位采样，通带至 3 kHz，阻带从 6 kHz 开始。系数为 14 位有符号整数，有 13 个小数位，系数和恰为 8192。65 个抽头依靠对称性折叠成 33 次乘法，中心点只算一次。每个周期复用一个乘法器，历史采样保存在双端口存储器中。

| 端口 | 约定 |
| --- | --- |
| `clk`、`rst` | 单时钟，上升沿同步高电平复位。启动先复位，复位清空历史有效计数并丢弃未完成的输入和输出。 |
| `in_valid`、`in_ready`、`in_data` | 两个握手信号都高时接收一个有符号采样。等待期间保持输入值及 valid。 |
| `out_valid`、`out_ready`、`out_data` | 两者都高时取走结果。下游暂停时输出数据、标志与 valid 保持不变。 |
| `clipped` | 与有效输出同步，表示舍入结果越界，已饱和至有符号范围的上界或下界。 |

输入在边沿 0 被接受。令 `P = (抽头数 + 1) / 2`，则第 `P + 4` 个边沿之后输出有效，最早在第 `P + 5` 个边沿取走并同时接受下一个输入。默认无阻塞时每 38 拍可接受一个样本。滤波器的群延迟另计，为 32 个采样周期，约 0.667 ms。实时采样源无法等待时，需要保证下游吞吐量或增加缓冲。

默认电路在 xc7a75tfgg484-2 的 50 MHz 测试工程内实现，滤波器本身使用 **143 个 LUT、64 个触发器、1 个 DSP48E1 和 1 个 RAMB18E1**。项目提供仿真音频、合成与布线记录，未在板上驱动音频设备。更换器件、时钟或连接方式后要重新检查时序。

## 可复现性

- [验证说明](docs/validation.md) 包含数值算法、接口延迟、两组 Vivado 布线后仿真、一处真实的地址错误及其回归方法。
- [12 组 RTL 结果](evidence/matrix.json) 共检查 31,794 个输出，包含 996 次饱和和 47,901 拍输出等待。
- [SynthLab 联合仿真](evidence/synthlab/summary.json) 的 24,000 个样本及削顶标志逐个匹配直接卷积。可分别下载[原声](evidence/synthlab/dry.wav)和[滤波结果](evidence/synthlab/filtered.wav)。
- [实现记录](evidence/implementation.json) 保存了 RTL 和参考数据的 SHA-256，方便核对测试对应的电路。

本项目采用 [MIT 许可](LICENSE)。外部工具按各自许可提供。工作台可离线运行，生成的 RTL 不依赖运行时 IP。
