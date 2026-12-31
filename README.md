# HxoyNii2Dcm

[![PyPI version](https://img.shields.io/pypi/v/HxoyNii2Dcm.svg)](https://pypi.org/project/HxoyNii2Dcm/)
[![Python versions](https://img.shields.io/pypi/pyversions/HxoyNii2Dcm.svg)](https://pypi.org/project/HxoyNii2Dcm/)
[![CI](https://github.com/HxoyCodeRepo/HxoyNii2Dcm/actions/workflows/ci.yml/badge.svg)](https://github.com/HxoyCodeRepo/HxoyNii2Dcm/actions/workflows/ci.yml)
[![License: BSD-3-Clause](https://img.shields.io/badge/License-BSD_3--Clause-blue.svg)](https://github.com/HxoyCodeRepo/HxoyNii2Dcm/blob/main/LICENSE)

基于 Python（`nibabel` + `pydicom` + `numpy`）将 3D NIfTI（`.nii` / `.nii.gz`）医学影像无损转换为符合 DICOM 标准的单帧序列（Single-Frame DICOM Series）。

## 核心特性

* **多模态标准支持**：
  * **CT（`-d CT`）**：完整支持 CT Image Storage SOP Class（`1.2.840.10008.5.1.4.1.1.2`）与 Hounsfield Unit（HU）无损编码（默认 `uint16` + 动态 `RescaleIntercept` / `RescaleSlope` + `RescaleType='HU'`，同时支持 `--signed` 输出有符号 `int16`），内置临床窗宽窗位预设（软组织、肺窗、骨窗、脑窗、腹部、血管等）。
  * **MR（`-d MR`）**：MR Image Storage（`1.2.840.10008.5.1.4.1.1.4`），全 16-bit 动态范围（`BitsStored=16, HighBit=15`），浮点/负值自动线性映射至 16-bit 并写入精确 `RescaleSlope`/`RescaleIntercept`。
  * **SVR（`-d SVR`）**：3D 胎儿脑 MRI SVRTK 重建 DICOM。
  * **通用（省略 `-d` 或 `-d SC`）**：合法的 Secondary Capture Image Storage（`1.2.840.10008.5.1.4.1.1.7`），可被所有 DICOM 阅读器直接打开。
* **精确 3D 空间几何（RAS+ → LPS+）**：
  * 严格按照 DICOM PS3.3 C.7.6.2.1.1 从 NIfTI 仿射矩阵直接计算 `ImagePositionPatient`、`ImageOrientationPatient`、`PixelSpacing`、`SliceThickness` 与 `SliceLocation`，兼容轴位、冠状位、矢状位与任意斜位。
  * 所有 `DS` 字段严格限制在 DICOM 16 字节规范以内并保留高精度（无 2 位小数截断）。
* **中文 PACS / 参考 DICOM 元数据迁移（`-r`）**：
  * 默认使用 UTF-8（`ISO_IR 192`），安全迁移含中文患者姓名、医院名称、检查描述的参考 DICOM（支持 `GB18030` / `ISO_IR 192` 等编码源），不会触发编码异常。
* **现代环境兼容**：支持 Python `3.9`–`3.13+` 以及 `pydicom 2.x` / `3.x`。

---

## 安装

从 PyPI 安装：

```bash
pip install HxoyNii2Dcm
```

从源码安装：

```bash
pip install .
```

开发与测试安装：

```bash
pip install -e ".[dev]"
pytest
```

安装后同时提供 `HxoyNii2Dcm` 和 `hxoy-nii2dcm` 两个命令行入口。

---

## 使用方式

### CT（Hounsfield Unit 无损转换）

```bash
# 默认软组织窗 (40/400)，uint16 + RescaleIntercept=-1024
HxoyNii2Dcm ct.nii.gz ./out_ct -d CT

# 指定肺窗预设（可选：soft_tissue, lung, bone, brain, abdomen, mediastinum, liver, stroke, angio, auto）
HxoyNii2Dcm ct.nii.gz ./out_ct_lung -d CT --window lung

# 自定义窗位,窗宽（WC,WW）
HxoyNii2Dcm ct.nii.gz ./out_ct_custom -d CT --window -500,1500

# 使用有符号 int16 (PixelRepresentation=1) 存储 HU
HxoyNii2Dcm ct.nii.gz ./out_ct_signed -d CT --signed

# 迁移参考 CT DICOM 的患者/检查/设备/扫描参数（支持中文）
HxoyNii2Dcm ct.nii.gz ./out_ct_ref -d CT -r reference_ct.dcm
```

### MR / SVR / 通用 DICOM

```bash
# MRI 序列
HxoyNii2Dcm mri.nii.gz ./out_mr -d MR

# 3D SVRTK 重建
HxoyNii2Dcm svr.nii.gz ./out_svr -d SVR

# 通用 Secondary Capture DICOM
HxoyNii2Dcm volume.nii.gz ./out_sc
```

> 说明：长选项同时兼容连字符（`--dicom-type` / `--ref-dicom`）和下划线（`--dicom_type` / `--ref_dicom`）；输出目录不存在时会自动创建。

### Python API

```python
from hxoy_nii2dcm import run_nii2dcm

written = run_nii2dcm(
    input_nii_path="ct.nii.gz",
    output_dcm_path="./out_ct",
    dicom_type="CT",
    ref_dicom_file="reference_ct.dcm",
    window="lung",
)
```

### Docker

```bash
docker build -t hxoy-nii2dcm .

# 通过 -v 挂载宿主机目录
docker run --rm -v "$(pwd):/data" hxoy-nii2dcm /data/ct.nii.gz /data/out_ct -d CT --window lung
```

---

## License

基于 BSD 3-Clause 协议开源（见项目根目录 `LICENSE` 文件；早期基础架构参考自 `tomaroberts/nii2dcm`）。
