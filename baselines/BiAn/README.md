# BiAn Baseline for AIOps 2026 Benchmark

This is an example adaptation of the BiAn method for the AIOps 2026 Benchmark. It is not an official implementation released by the original paper authors and does not reproduce the complete original system. A simple rolling median/MAD five-sigma detector with per-metric floors and persistence generates candidate events. Candidate evidence ranking and a local BiAn 32B inference step then produce root-cause Top 5 and fault-category predictions. This baseline demonstrates the end-to-end benchmark workflow.

## Paper

Chenxu Wang et al., “Towards LLM-Based Failure Localization in Production-Scale Networks,” *Proceedings of the ACM SIGCOMM 2025 Conference*, pp. 496–511, 2025. [DOI: 10.1145/3718958.3750505](https://doi.org/10.1145/3718958.3750505).

```bibtex
@inproceedings{wang2025towards,
  author    = {Chenxu Wang and Xumiao Zhang and Runwei Lu and Xianshang Lin and
               Xuan Zeng and Xinlei Zhang and Zhe An and Gongwei Wu and
               Jiaqi Gao and Chen Tian and Guihai Chen and Guyue Liu and
               Yuhong Liao and Tao Lin and Dennis Cai and Ennan Zhai},
  title     = {Towards LLM-Based Failure Localization in Production-Scale Networks},
  booktitle = {Proceedings of the ACM SIGCOMM 2025 Conference},
  series    = {SIGCOMM '25},
  pages     = {496--511},
  year      = {2025},
  publisher = {Association for Computing Machinery},
  address   = {New York, NY, USA},
  doi       = {10.1145/3718958.3750505}
}
```

## Requirements and model

- Python 3.12 and CUDA-compatible PyTorch/vLLM; tested versions are pinned in `requirements.txt`.
- DeepSeek-R1-Distill-Qwen-32B weights downloaded separately. Model weights are not included.
- The public benchmark repository checkout and the Phase 3 ZIP archives overlapping the selected UTC interval.

Create an environment with compatible CUDA wheels for PyTorch and vLLM, then install the dependencies:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The runner uses local vLLM inference and does not require an API key. Set `NCCL_SOCKET_IFNAME` in the environment if needed by the host. Model path, GPU IDs, interval, output directory, and detector/inference settings are configurable through the command line and `config.example.json`.

## Data and run

Keep the public benchmark checkout (including `manifest.csv` and `metadata/`) and downloaded release ZIPs available locally. Export `START_UTC` and `END_UTC` for the desired UTC interval; the end time is exclusive. The adapter reads the ZIPs directly and writes only the selected time interval to the output directory. It uses public Phase 3 telemetry and metadata.

```bash
python run.py \
  --data-root /path/to/open_source_v1/data \
  --repo /path/to/AIOps-2026-Benchmark \
  --start "$START_UTC" \
  --end "$END_UTC" \
  --model /path/to/DeepSeek-R1-Distill-Qwen-32B \
  --gpus 0,1 \
  --output /path/to/output \
  --config config.example.json
```

Times are UTC, and `--end` is exclusive. The selected Phase 3 interval must overlap partitions for all eight sites. Use one to three GPUs and set `tensor_parallel_size` in the config to match `--gpus`.

## Prediction output

The run writes a frozen `predictions.jsonl` with one record per detected event. Each record contains `prediction_id`, UTC `start_time` and `end_time`, five ranked `root_cause_top5` network-element IDs, and a `fault_category` with `major_category` and `sub_category`. `FROZEN.json` records the prediction hash and model configuration. Candidate evidence ranking is part of the RCA pipeline; the benchmark evaluator and benchmark scoring code are not included.

This repository contains no benchmark telemetry, ground truth, model weights, or API credentials.
