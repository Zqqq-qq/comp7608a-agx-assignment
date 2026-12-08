# 在 Windows 上跑通 `gpusim`（我们的记录，非作者环境）

本文件记录**我们**在 Windows 机器上编译并运行 `gpusim/` 时遇到的问题与改法。
发布包本身未改动；下面 3 处补丁只作用于我们的本地副本，供作者参考是否上游。

## 环境

| 项 | 值 |
| --- | --- |
| OS | Windows 11 |
| GPU | NVIDIA RTX 5060 Ti（16 GB，sm_120） |
| torch | `2.11.0+cu128`（`cuda.is_available() == True`） |
| CUDA toolkit | 12.8（`nvcc` 在 PATH） |
| MSVC | Visual Studio 2022 BuildTools，`cl` 14.44.35207 |
| ninja | 1.13.2（`pip install ninja`） |
| Python | 3.12 |

## 问题 1：缺 ninja

`RuntimeError: Ninja is required to load C++ extensions` → `pip install ninja`，并把装出来的
`bin/ninja.exe` 目录加进 `PATH`（Windows 上 wheel 把可执行文件放在 `<target>/bin/`，不是 Python 包的 `data/bin`）。

## 问题 2：TEMP 不可写（我们的沙箱环境）

`nvcc fatal : Could not open output file ...` / `c1xx: fatal error C1083: ... Permission denied`。
把 `TEMP`/`TMP` 指到工作区目录即可（非发布包问题）。

## 问题 3：`error C2872: "std": 不明确的符号`（MSVC 14.44 + torch 2.11）

发生在 `torch/include/torch/csrc/dynamo/compiled_autograd.h`。torch 自己已经知道这段有问题：

```cpp
#if defined(_WIN32) && (defined(USE_CUDA) || defined(USE_ROCM))
    // NB: the if-constexpr usage triggers compilation errors on Windows ...
    TORCH_CHECK_NOT_IMPLEMENTED(false, "torch.compile not supported on Windows");
#else
    if constexpr (std::is_same_v<T, at::Tensor>) { ... }
#endif
```

`torch.utils.cpp_extension` 编译扩展时**不定义** `USE_CUDA`，于是 Windows 上反而走进了那条被注释为"会编译失败"的分支。

改法（torch 的本意就是 Windows 上不编这段）：

```cpp
#if defined(_WIN32)   // patched: 触发 torch 自己的 Windows workaround（pytorch PR 144707）
```

该头文件里另有 17 处 `::std::`，一并改成 `std::`（等价，避免 MSVC 的限定名解析问题）。

## 问题 4：`LNK2019` 找不到 `at::TensorBase::data_ptr<long>`（Windows 特有）

torch 的 Windows DLL **没有导出** `data_ptr<int64_t>` 这个显式特化（Linux 上可用）。
发布包里 10 处用到它：

| 文件 | 处数 |
| --- | ---: |
| `gpusim/shoot.py` | 7 |
| `gpusim/grenades_cuda.py` | 3 |

改法（不实例化该模板，直接转指针）：

```cpp
// 原：x.data_ptr<long>()
reinterpret_cast<long*>(x.data_ptr())
```

`rounds_cuda.py` 里的 `#define LLP(t) ((long long*)(t).data_ptr<int64_t>())` 若报同样的错，同样改法。

## 问题 5：`observe()` 需要 `audio=True`（API 说明，非 Windows 问题）

不传 `audio=True` 时 `sim.audio is None`，`observe()` 会抛
`AttributeError: 'NoneType' object has no attribute 'flush'`。训练要观测就带上 `audio=True`。

## 编译与吞吐（我们的实测）

- 首次 JIT 编译约 3 分钟（kernel 缓存后再次构建 67 秒；
  缓存目录 `TORCH_EXTENSIONS_DIR`）；
- `sim.observe()` 返回 `[E, 10, 1047]` 的 float 张量；
- 吞吐（nevaio，随机动作，`audio=True`）：

| E | graph | 决策/秒 | 峰值显存 |
| ---: | :---: | ---: | ---: |
| 64 | 默认 | 2,801 | — |
| 2,048 | True | 88,365 | 0.6 GB |
| 4,096 | False | 71,622 | 1.1 GB |
| 4,096 | True | 153,053 | 1.5 GB |
| 8,192 | True | 251,631 | 2.2 GB |
| 16,384 | True | **348,071** | 4.4 GB |
| 32,768 | True | 374,157 | 8.8 GB |

对比：`fpssim` CPU 单进程 **597 决策/秒**；我们原来的 FPS Lab 约 3,400 步/秒。
**E=16384 + `graph=True` 约为 lab 的 100 倍、CPU fpssim 单核的 580 倍**，显存仅 4.4 GB。

作者 README 写 R6000 上约 1.06M；我们在 5060 Ti 上到 35 万，属于同量级的正常差距。

## 复现

```powershell
$env:TORCH_DONT_CHECK_COMPILER_ABI = "1"      # 中文 Windows 上 torch 解析 cl 输出会崩
$env:TEMP = "<writable dir>"; $env:TMP = $env:TEMP
$env:FPS_STATIC_DIR = "<data>/data/static"
$env:FPS_ASSET_DIR  = "<data>/ref/assets"
$env:FPS_DATA       = "<data>/data"
$env:TORCH_EXTENSIONS_DIR = "<data>/tmp/torch_ext"
python _gpu_bench2.py   # 见我们的临时脚本
```

## 仍未验证

- `validate/visibility.py` 依赖的 `tools/vis_pairs.py`、`tools/grenade_extract.py` 不在发布包里；
- `gpusim` 与 CPU `Arena` 的 parity 测试我们只做了"能构造、能 step、能 observe、吞吐正确"，
  **尚未**跑 `gpusim/test_*.py` 的逐字段对拍。
